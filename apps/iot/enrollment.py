import secrets
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework.exceptions import PermissionDenied, Throttled

from apps.actuators.models import ActuatorCommand
from apps.iot.models import Device, Pairing, PairingRate
from apps.iot.scope import buildings_for
from apps.iot.services import key_digest, locked_device

PAIRING_TTL = timedelta(minutes=10)
KEY_TTL = timedelta(days=365)


def code_digest(code):
    return salted_hmac("smartfarm.iot.pairing", code, algorithm="sha256").hexdigest()


def stop_commands(device):
    device.commands.filter(status=ActuatorCommand.Status.PENDING).update(
        status=ActuatorCommand.Status.CANCELLED
    )


@transaction.atomic
def issue(identifier, name, space, actor, device=None, *, transport="secure"):
    Pairing.objects.filter(identifier=identifier).update(expires_at=F("expires_at"))
    if device:
        device = locked_device(device.pk)
        if device.space_id != space.pk:
            raise PermissionDenied("L’emplacement a changé. Actualisez la page.")
        if device.identifier != identifier and (
            device.key_expires_at or Device.objects.filter(identifier=identifier).exists()
        ):
            raise PermissionDenied("L’emplacement a changé. Actualisez la page.")
    elif Device.objects.filter(identifier=identifier).exists():
        raise PermissionDenied("Cet identifiant est déjà enregistré.")
    if Pairing.objects.filter(identifier=identifier, expires_at__gt=timezone.now(), consumed_at__isnull=True).exclude(issued_by=actor).exists() and not actor.is_superuser:
        raise PermissionDenied("Une association est déjà en préparation pour cet identifiant.")
    if device:
        Pairing.objects.filter(target=device).exclude(identifier=identifier).delete()
    code = secrets.token_urlsafe(16)
    Pairing.objects.update_or_create(identifier=identifier, defaults={
        "code_digest": code_digest(code), "expires_at": timezone.now() + PAIRING_TTL,
        "transport": transport,
        "space": space, "name": name, "issued_by": actor, "target": device,
        "consumed_at": None, "claimed_device": None,
    })
    return code


def throttle(source):
    slot = int(timezone.now().timestamp()) // 60
    for key, limit in (("global", 120), (source or "unknown", 15)):
        entry, _ = PairingRate.objects.get_or_create(
            bucket=key, defaults={"minute": slot, "count": 0}
        )
        PairingRate.objects.filter(pk=entry.pk, minute__lt=slot).update(minute=slot, count=0)
        if not PairingRate.objects.filter(pk=entry.pk, minute=slot, count__lt=limit).update(
            count=F("count") + 1
        ):
            raise Throttled(wait=60)


@transaction.atomic
def redeem(identifier, code, key, firmware, *, transport="secure"):
    pairing_query = Pairing.objects.filter(identifier=identifier)
    pairing_query.update(expires_at=F("expires_at"))
    pairing = pairing_query.select_related("space__building").first()
    now = timezone.now()
    digest = key_digest(key)
    rejected = PermissionDenied("Code d’association invalide ou expiré.")
    if not pairing or pairing.transport != transport or pairing.expires_at <= now or not constant_time_compare(
        pairing.code_digest, code_digest(code)
    ):
        raise rejected
    permission = "iot.change_device" if pairing.target_id else "iot.add_device"
    if not (
        pairing.space.is_active and pairing.space.building.is_active
        and pairing.issued_by.has_perm(permission)
        and buildings_for(pairing.issued_by).filter(pk=pairing.space.building_id).exists()
    ):
        raise rejected
    if pairing.consumed_at:
        device = Device.objects.filter(pk=pairing.claimed_device_id, enabled=True).first()
        if not device or not constant_time_compare(device.key_digest, digest):
            raise rejected
        return device
    if pairing.target_id:
        device = locked_device(pairing.target_id)
        if (device.space_id != pairing.space_id
                or (device.key_expires_at and device.identifier != identifier)
                or Device.objects.filter(identifier=identifier).exclude(pk=device.pk).exists()):
            raise rejected
        stop_commands(device)
        device.identifier = identifier
    else:
        if Device.objects.filter(identifier=identifier).exists():
            raise rejected
        device = Device(identifier=identifier, name=pairing.name, space=pairing.space)
    device.enabled = True
    device.archived_at = None
    device.key_digest = digest
    device.access_mode = transport
    device.key_expires_at = now + KEY_TTL
    device.firmware = firmware
    device.last_seen_at = None
    device.relay = ""
    device.relay_reported_at = None
    device.connection_session = ""
    device.save()
    pairing.claimed_device = device
    pairing.consumed_at = now
    pairing.save(update_fields=("consumed_at", "claimed_device"))
    return device


@transaction.atomic
def revoke(device, archive=False):
    device = locked_device(device.pk)
    device.enabled = False
    device.key_digest = ""
    device.key_expires_at = timezone.now()
    device.relay = ""
    device.relay_reported_at = None
    if archive:
        device.archived_at = timezone.now()
    device.save(update_fields=("enabled", "key_digest", "key_expires_at", "relay", "relay_reported_at", "archived_at"))
    stop_commands(device)
    Pairing.objects.filter(target=device).delete()
    Pairing.objects.filter(identifier=device.identifier).delete()
