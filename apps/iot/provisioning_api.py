from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.iot import enrollment, services
from apps.iot.api import DeviceView, RELAY
from apps.iot.models import Device
from apps.iot.scope import buildings_for
from apps.iot.transport import request_mode


class PairInput(serializers.Serializer):
    identifier = serializers.RegexField(r"^sf-[0-9a-f]{12}\Z")
    code = serializers.RegexField(r"^[A-Za-z0-9_-]{22}\Z")
    key = serializers.RegexField(r"^[0-9a-f]{64}\Z")
    firmware = serializers.RegexField(r"^[A-Za-z0-9._+-]{1,32}\Z")


class HeartbeatInput(serializers.Serializer):
    session = serializers.RegexField(r"^[0-9a-f]{32}\Z")
    relay = serializers.ChoiceField(choices=RELAY)
    firmware = serializers.RegexField(r"^[A-Za-z0-9._+-]{1,32}\Z")
    hardware_model = serializers.ChoiceField(choices=("esp32-sen66-v1",), required=False)
    ota_capacity = serializers.IntegerField(min_value=0, max_value=16000000, required=False)
    firmware_build = serializers.IntegerField(min_value=0, max_value=2147483647, required=False)


@method_decorator(never_cache, name="dispatch")
class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"service": "SmartFarm", "provisioning": 1},
                        headers={"X-SmartFarm-Mode": request_mode(request) or "legacy"})


@method_decorator(never_cache, name="dispatch")
class PairView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    http_method_names = ["post", "options"]

    def post(self, request):
        mode = request_mode(request)
        if mode is None:
            raise PermissionDenied("Connexion HTTPS ou réseau local autorisé requis.")
        enrollment.throttle(request.META.get("REMOTE_ADDR"))
        serializer = PairInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        device = enrollment.redeem(**serializer.validated_data, transport=mode)
        return Response({"identifier": device.identifier, "space_id": device.space_id})


class HeartbeatView(DeviceView):
    def post(self, request, device_id):
        if request_mode(request) is None:
            raise PermissionDenied("Connexion HTTPS ou réseau local autorisé requis.")
        device = self.device(request, device_id, require_session=False)
        serializer = HeartbeatInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        capabilities = {field: data.pop(field) for field in ("hardware_model", "ota_capacity", "firmware_build") if field in data}
        device = services.heartbeat(device, **data)
        if capabilities:
            Device.objects.filter(pk=device.pk, key_digest=device.key_digest).update(**capabilities)
        return Response({"space_id": device.space_id})


class AccessInput(serializers.Serializer):
    archive = serializers.BooleanField(default=False)
    hardware_id = serializers.RegexField(r"^sf-[0-9a-f]{12}\Z", required=False)


@method_decorator(never_cache, name="dispatch")
class AccessView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, device_id, action):
        if request_mode(request) is None or not request.user.has_perm("iot.change_device"):
            raise PermissionDenied("Une autorisation de gestion et HTTPS sont requis.")
        devices = Device.objects.filter(space__building__in=buildings_for(request.user))
        target = get_object_or_404(devices, identifier=device_id)
        with transaction.atomic():
            return self.manage(request, target.pk, action)

    def manage(self, request, device_pk, action):
        device = services.locked_device(device_pk)
        if not buildings_for(request.user).filter(pk=device.space.building_id).exists():
            raise PermissionDenied("Accès non autorisé.")
        serializer = AccessInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        if action == "renew":
            identifier = serializer.validated_data.get("hardware_id", device.identifier)
            PairInput().fields["identifier"].run_validation(identifier)
            code = enrollment.issue(identifier, device.name, device.space, request.user, device, transport=request_mode(request))
            return Response({"identifier": identifier, "code": code, "expires_in": 600})
        archive = serializer.validated_data["archive"]
        if archive and not request.user.has_perm("iot.delete_device"):
            raise PermissionDenied("Désassociation non autorisée.")
        enrollment.revoke(device, archive=archive)
        return Response(status=204)
