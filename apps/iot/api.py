from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.utils.decorators import method_decorator
from rest_framework import serializers
from rest_framework.authentication import BaseAuthentication, SessionAuthentication, TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.actuators.models import ActuatorCommand
from apps.iot.models import Device, METRICS
from apps.iot.scope import buildings_for
from apps.iot import services
from apps.iot.transport import request_mode

RELAY = ActuatorCommand.Value.choices


class DeviceAuthentication(BaseAuthentication):
    def authenticate(self, request):
        identifier = request.headers.get("X-Device-ID", "")
        key = request.headers.get("X-Device-Key", "")
        if not identifier or not key or len(identifier) > 64 or len(key) > 256:
            raise AuthenticationFailed("Identifiants ESP32 requis.")
        digest = services.key_digest(key)
        device = Device.objects.filter(identifier=identifier, enabled=True).first()
        if (
            device is None or device.access_expired
            or not constant_time_compare(device.key_digest, digest)
            or (device.key_expires_at and device.access_mode != request_mode(request))
            or (settings.SMARTFARM_PROTECTED and request_mode(request) is None)
        ):
            raise AuthenticationFailed("Identifiants ESP32 invalides.")
        return AnonymousUser(), device

    def authenticate_header(self, request):
        return "DeviceKey"


class MeasurementInput(serializers.Serializer):
    device_id = serializers.SlugField(max_length=64)
    space_id = serializers.IntegerField(min_value=1, max_value=9223372036854775807, required=False)
    relay = serializers.ChoiceField(choices=RELAY)

    def get_fields(self):
        fields = super().get_fields()
        for name, (_, _, minimum, maximum) in METRICS.items():
            field_type = serializers.IntegerField if name == "co2" else serializers.FloatField
            fields[name] = field_type(min_value=minimum, max_value=maximum, allow_null=True)
        return fields

    def validate(self, attrs):
        # This also rejects non-finite floats supplied as JSON strings.
        for name, (_, _, minimum, maximum) in METRICS.items():
            value = attrs[name]
            if value is not None and not minimum <= value <= maximum:
                raise serializers.ValidationError({name: "Valeur hors plage ou non finie."})
        if all(attrs[name] is None for name in METRICS):
            raise serializers.ValidationError("Au moins une mesure valide est requise.")
        return attrs


class CommandInput(serializers.Serializer):
    command = serializers.ChoiceField(choices=RELAY)


class AckInput(serializers.Serializer):
    success = serializers.BooleanField()
    relay = serializers.ChoiceField(choices=RELAY)


def command_json(command):
    if command is None:
        return None
    return {
        "id": str(command.dispatch_id),
        "actuator_id": command.actuator_id,
        "command": command.value,
        "status": command.status,
        "expires_at": command.expires_at,
        "remaining_ms": max(0, int((command.expires_at - timezone.now()).total_seconds() * 1000)),
        "acknowledged_at": command.acknowledged_at,
    }


@method_decorator(never_cache, name="dispatch")
class DeviceView(APIView):
    authentication_classes = [DeviceAuthentication]

    permission_classes = []

    def device(self, request, identifier, *, require_session=True):
        if request.auth.identifier != identifier:
            raise PermissionDenied("Appareil non autorisé.")
        if require_session and request.auth.key_expires_at:
            session = request.headers.get("X-Device-Session", "")
            if not session or not constant_time_compare(request.auth.connection_session, session):
                raise PermissionDenied("Un heartbeat authentifié est requis.")
        return request.auth


class MeasurementView(DeviceView):
    def post(self, request):
        serializer = MeasurementInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)
        device = self.device(request, values.pop("device_id"))
        space_id = values.pop("space_id", None)
        if space_id is None and not device.key_expires_at:
            raise serializers.ValidationError({"space_id": "Ce champ est obligatoire."})
        raw_sample = request.headers.get("X-SmartFarm-Sample", "")
        sample_id = serializers.UUIDField().run_validation(raw_sample) if raw_sample else None
        reading = services.ingest(device, space_id or device.space_id, values, sample_id=sample_id)
        return Response({"id": reading.pk, "origin": "SEN66", "received_at": reading.received_at}, status=201)


class NextCommandView(DeviceView):
    def get(self, request, device_id):
        device = self.device(request, device_id)
        relay = request.query_params.get("relay")
        if relay is not None:
            relay = serializers.ChoiceField(choices=RELAY).run_validation(relay)
        return Response({"command": command_json(services.next_command(device, relay))})


class AckView(DeviceView):
    def post(self, request, device_id, command_id):
        device = self.device(request, device_id)
        serializer = AckInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        command = services.acknowledge(device, command_id, **serializer.validated_data)
        if command is None:
            raise Http404
        return Response(command_json(command))


class ManualCommandView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, actuator_id):
        if not request.user.has_perm("actuators.add_actuatorcommand"):
            raise PermissionDenied("Ce compte ne peut pas commander un relais.")
        devices = Device.objects.all()
        if settings.SMARTFARM_PROTECTED:
            devices = devices.filter(space__building__in=buildings_for(request.user))
        device = get_object_or_404(devices, actuator_id=actuator_id)
        serializer = CommandInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        command, created = services.manual_command(
            device.pk, actuator_id, serializer.validated_data["command"],
            actor=request.user if settings.SMARTFARM_PROTECTED else None,
        )
        return Response(command_json(command), status=201 if created else 200)

