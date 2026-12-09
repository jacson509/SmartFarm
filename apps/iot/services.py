from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied

from apps.actuators.models import ActuatorCommand
from apps.iot.models import Device, Reading
from apps.iot.scope import buildings_for

COMMAND_TTL = timedelta(seconds=45)
Status = ActuatorCommand.Status


class Conflict(APIException):
    status_code = 409
    default_detail = "La commande ne peut pas être traitée dans son état actuel."


def key_digest(key):
    return sha256(key.encode("utf-8")).hexdigest()


def locked_device(pk, digest=None):
    # An UPDATE as the first statement acquires the SQLite write lock before reading.
    devices = Device.objects.filter(pk=pk)
    if digest is not None:
        devices = devices.filter(key_digest=digest)
    if not devices.update(enabled=F("enabled")):
        raise PermissionDenied("Appareil indisponible.")
    return devices.select_related("space__building", "actuator").get()


def locked_contact(device):
    current = locked_device(device.pk, device.key_digest)
    if current.key_expires_at and current.connection_session != device.connection_session:
        raise PermissionDenied("La session de l’appareil a changé.")
    return current


def device_available(device):
    return device.enabled and not device.access_expired and device.space.is_active and device.space.building.is_active


def relay_available(device):
    return (
        device_available(device) and device.actuator_id
        and device.actuator.is_active and device.actuator.space_id == device.space_id
    )


def expire_commands(now, device_id=None):
    pending = ActuatorCommand.objects.filter(
        status=Status.PENDING, device__isnull=False, expires_at__lte=now,
    )
    if device_id is not None:
        pending = pending.filter(device_id=device_id)
    # Avoid an SQLite write lock when polling a page with no expired commands.
    if pending.exists():
        pending.update(status=Status.EXPIRED)


def report_contact(device, now, relay=None):
    updates = {"last_seen_at": now}
    if relay and relay_available(device):
        updates.update(relay=relay, relay_reported_at=now)
    Device.objects.filter(pk=device.pk).update(**updates)


def enqueue(device, value, now, *, automatic=False):
    expire_commands(now, device.pk)
    pending = device.commands.filter(status=Status.PENDING).first()
    if pending:
        if pending.value == value:
            return pending, False
        raise Conflict("Une autre commande est en attente. Attendez sa confirmation ou son expiration.")
    return ActuatorCommand.objects.create(
        actuator=device.actuator, device=device, value=value, dispatch_id=uuid4(),
        requested_at=now, expires_at=now + COMMAND_TTL, automatic=automatic,
    ), True


def evaluate_automation(device, co2, relay, now):
    if not device.automatic or co2 is None or not relay_available(device):
        return
    desired = relay
    if co2 >= device.co2_on:
        desired = ActuatorCommand.Value.ON
    elif co2 <= device.co2_off:
        desired = ActuatorCommand.Value.OFF
    if desired == relay:
        return
    recent = now - timedelta(seconds=device.dwell_seconds)
    if device.commands.filter(
        Q(status=Status.PENDING, expires_at__gt=now)
        | Q(requested_at__gte=recent)
        | Q(acknowledged_at__gte=recent)
    ).exists():
        return
    enqueue(device, desired, now, automatic=True)


@transaction.atomic
def ingest(auth_device, space_id, values, *, sample_id=None):
    device = locked_contact(auth_device)
    if not device_available(device) or device.space_id != space_id:
        raise PermissionDenied("Cet appareil n’est pas autorisé pour cet espace.")
    now = timezone.now()
    if sample_id is None:
        reading = Reading.objects.create(device=device, space_id=space_id, received_at=now, **values)
    else:
        reading, created = Reading.objects.get_or_create(
            device=device, sample_id=sample_id, defaults={"space_id": space_id, "received_at": now, **values}
        )
        if not created:
            return reading
    report_contact(device, now, reading.relay)
    evaluate_automation(device, reading.co2, reading.relay, now)
    return reading


@transaction.atomic
def heartbeat(auth_device, session, relay, firmware):
    device = locked_device(auth_device.pk, auth_device.key_digest)
    if not device_available(device):
        raise PermissionDenied("Appareil indisponible.")
    if device.connection_session != session:
        device.commands.filter(status=Status.PENDING).update(status=Status.CANCELLED)
    Device.objects.filter(pk=device.pk).update(connection_session=session, firmware=firmware)
    report_contact(device, timezone.now(), relay)
    return device


@transaction.atomic
def manual_command(device_id, actuator_id, value, actor=None):
    device = locked_device(device_id)
    if actor is not None and not buildings_for(actor).filter(pk=device.space.building_id).exists():
        raise PermissionDenied("Accès non autorisé.")
    if device.actuator_id != actuator_id or not relay_available(device):
        raise Conflict("Le relais ou son emplacement est indisponible.")
    if device.automatic:
        raise Conflict("Sélectionnez le mode manuel pour piloter ce relais.")
    return enqueue(device, value, timezone.now())


@transaction.atomic
def next_command(auth_device, relay=None):
    device = locked_contact(auth_device)
    if not device_available(device):
        raise PermissionDenied("Appareil indisponible.")
    now = timezone.now()
    report_contact(device, now, relay)
    expire_commands(now, device.pk)
    if not relay_available(device):
        return None
    command = device.commands.filter(status=Status.PENDING, actuator_id=device.actuator_id).first()
    if command and not command.delivered_at:
        ActuatorCommand.objects.filter(pk=command.pk).update(delivered_at=now)
        command.delivered_at = now
    return command


@transaction.atomic
def acknowledge(auth_device, command_id, success, relay):
    device = locked_contact(auth_device)
    if not device_available(device):
        raise PermissionDenied("Appareil indisponible.")
    command = device.commands.filter(dispatch_id=command_id, delivered_at__isnull=False).first()
    if command is None:
        return None
    if success and relay != command.value:
        raise Conflict("L’état rapporté diffère de l’état demandé.")
    if command.acknowledged_at:
        if command.status == (Status.EXECUTED if success else Status.FAILED) and command.reported_relay == relay:
            return command
        raise Conflict("Une confirmation différente est déjà enregistrée.")
    now = timezone.now()
    # A late first acknowledgement cannot change an expired command into an execution.
    expire_commands(now, device.pk)
    command.refresh_from_db()
    if command.status != Status.PENDING:
        return command
    report_contact(device, now, relay)
    command.status = Status.EXECUTED if success else Status.FAILED
    command.reported_relay = relay
    command.acknowledged_at = now
    command.executed_at = now if success else None
    fields = ("status", "reported_relay", "acknowledged_at", "executed_at")
    ActuatorCommand.objects.filter(pk=command.pk).update(**{field: getattr(command, field) for field in fields})
    return command

