import hashlib
import re
import subprocess
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from rest_framework import serializers
from rest_framework.response import Response

from apps.iot.api import DeviceView
from apps.iot.models import Device, FirmwareJob, FirmwareRelease
from apps.iot.transport import request_mode

BOARD = "esp32-sen66-v1"
MAX_IMAGE = 0x140000
ACTIVE = (FirmwareJob.State.QUEUED, FirmwareJob.State.DOWNLOADING, FirmwareJob.State.REBOOTING)


def release_manifest(release):
    return (f"smartfarm-release-v1\n{release.board}\n{release.version}\n{release.build}\n"
            f"{release.size}\n{release.sha256}\n").encode("ascii")


def job_manifest(identifier, job, challenge):
    action = "rollback" if job.rollback else "update"
    release = job.release
    return (f"smartfarm-job-v1\n{identifier}\n{job.pk}\n{challenge}\n{action}\n"
            f"{release.build}\n{release.sha256}\n").encode("ascii")


def run_openssl(*args, payload):
    try:
        return subprocess.run([settings.SMARTFARM_OPENSSL, "dgst", "-sha256", *args],
                              input=payload, capture_output=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError("Outil de validation des signatures indisponible.") from error


def verify_release(release):
    public = settings.SMARTFARM_OTA_RELEASE_PUBLIC
    if not public or not Path(public).is_file():
        raise ValueError("La clé publique de distribution OTA doit être configurée.")
    with TemporaryDirectory() as directory:
        signature = Path(directory) / "signature.der"
        signature.write_bytes(release.signature)
        result = run_openssl("-verify", public, "-signature", str(signature), payload=release_manifest(release))
        if result.returncode:
            raise ValueError("Signature du firmware invalide.")


def sign_job(identifier, job, challenge):
    private = settings.SMARTFARM_OTA_CONTROL_PRIVATE
    if not private or not Path(private).is_file():
        raise ValueError("La clé d’autorisation OTA doit être configurée.")
    result = run_openssl("-sign", private, payload=job_manifest(identifier, job, challenge))
    if result.returncode or not 60 <= len(result.stdout) <= 80:
        raise ValueError("Impossible de signer la demande OTA.")
    return result.stdout.hex()


def import_release(user, image, signature, version, build):
    if not image or not signature or not image.name.lower().endswith(".bin"):
        raise ValueError("Sélectionnez un fichier d’application .bin et sa signature .sig.")
    if not re.fullmatch(r"[A-Za-z0-9._+~-]{1,32}", version or ""):
        raise ValueError("Version invalide.")
    if not re.fullmatch(r"[1-9][0-9]{0,9}", build or "") or int(build) > 2147483647:
        raise ValueError("Numéro de compilation invalide.")
    if not 256 <= image.size <= MAX_IMAGE or not 60 <= signature.size <= 80:
        raise ValueError("Taille de l’image ESP32 ou de sa signature incompatible.")
    data = image.read(MAX_IMAGE + 1)
    if (len(data) != image.size or data[0] != 0xe9 or not 1 <= data[1] <= 16
            or data[12:14] != b"\0\0" or data[32:36] != b"\x32\x54\xcd\xab"):
        raise ValueError("Image d’application ESP32 incompatible.")
    release = FirmwareRelease(
        board=BOARD, version=version, build=int(build), size=len(data),
        sha256=hashlib.sha256(data).hexdigest(), signature=signature.read(81),
        image=data, uploaded_by=user,
    )
    verify_release(release)
    try:
        release.save()
    except IntegrityError as error:
        raise ValueError("Ce numéro de compilation est déjà enregistré.") from error


def expire_jobs(device=None):
    jobs = FirmwareJob.objects.filter(state__in=ACTIVE, expires_at__lte=timezone.now())
    if device:
        jobs = jobs.filter(device=device)
    jobs.update(state=FirmwareJob.State.FAILED, detail="Délai dépassé.", updated_at=timezone.now())


@transaction.atomic
def enqueue_release(user, device, release, rollback=False):
    if not device.enabled or device.access_expired or not device.space.is_active or not device.space.building.is_active:
        raise ValueError("Cet appareil est indisponible.")
    if (not device.key_expires_at or device.hardware_model != release.board
            or device.ota_capacity < release.size):
        raise ValueError("La carte n’a pas confirmé sa compatibilité OTA avec cette image.")
    if rollback:
        if not (
            release.build < device.firmware_build and FirmwareJob.objects.filter(
                device=device, release=release, state=FirmwareJob.State.CONFIRMED
            ).exists()
        ):
            raise ValueError("Cette version n’a pas été confirmée sur cet appareil.")
    elif release.build <= device.firmware_build:
        raise ValueError("Choisissez une compilation plus récente.")
    if not settings.SMARTFARM_OTA_CONTROL_PRIVATE or not settings.SMARTFARM_OTA_RELEASE_PUBLIC:
        raise ValueError("Configurez la signature OTA avant de lancer la mise à jour.")
    expire_jobs(device)
    if FirmwareJob.objects.filter(device=device, state__in=ACTIVE).exists():
        raise ValueError("Une mise à jour est déjà en cours pour cet appareil.")
    return FirmwareJob.objects.create(
        device=device, release=release, requested_by=user, rollback=rollback,
        expires_at=timezone.now() + timedelta(minutes=20),
    )


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def firmware_dashboard(request):
    if not request.user.is_superuser or request_mode(request) is None:
        raise PermissionDenied("Administration SmartFarm requise.")
    devices = Device.objects.filter(enabled=True).select_related("space").order_by("identifier")
    releases = FirmwareRelease.objects.defer("image", "signature").order_by("-build")
    error = ""
    if request.method == "POST":
        try:
            action = request.POST.get("action")
            if action == "upload":
                import_release(request.user, request.FILES.get("image"), request.FILES.get("signature"),
                               request.POST.get("version"), request.POST.get("build"))
            elif action in ("update", "rollback"):
                device = get_object_or_404(devices, identifier=request.POST.get("device"))
                release = get_object_or_404(releases, pk=request.POST.get("release"))
                enqueue_release(request.user, device, release, rollback=action == "rollback")
            else:
                raise ValueError("Action inconnue.")
        except (ValueError, IntegrityError) as exc:
            error = str(exc) if isinstance(exc, ValueError) else "Une demande concurrente a déjà été enregistrée."
        else:
            return redirect("iot:firmware-dashboard")
    expire_jobs()
    catalog = list(releases)
    table = [
        (device, [item for item in catalog if item.board == device.hardware_model
                  and item.build > device.firmware_build and item.size <= device.ota_capacity])
        for device in devices
    ]
    return render(request, "iot/firmware.html", {
        "error": error, "table": table, "releases": catalog,
        "jobs": FirmwareJob.objects.select_related("device", "release").defer(
            "release__signature", "release__image"
        ).order_by("-created_at")[:100],
    })


class OtaView(DeviceView):
    def get_device(self, request, device_id):
        device = self.device(request, device_id)
        if not device.key_expires_at or not device.enabled or device.access_expired:
            raise Http404
        return device


class OtaOffer(OtaView):
    def get(self, request, device_id):
        device = self.get_device(request, device_id)
        challenge = serializers.RegexField(r"^[0-9a-f]{32}\Z").run_validation(request.query_params.get("challenge", ""))
        expire_jobs(device)
        job = device.firmware_jobs.filter(state__in=ACTIVE[:2]).select_related("release").defer("release__image").first()
        if not job:
            return Response({"job": None})
        release = job.release
        if release.board != device.hardware_model or release.size > device.ota_capacity:
            raise Http404
        try:
            authorization = sign_job(device.identifier, job, challenge)
        except ValueError as error:
            return Response({"detail": str(error)}, status=503)
        return Response({
            "job": job.pk, "board": release.board, "version": release.version,
            "build": release.build, "size": release.size, "sha256": release.sha256,
            "signature": bytes(release.signature).hex(), "authorization": authorization,
            "action": "rollback" if job.rollback else "update",
        })


class OtaImage(OtaView):
    def get(self, request, device_id, job_id):
        device = self.get_device(request, device_id)
        job = get_object_or_404(device.firmware_jobs.select_related("release"), pk=job_id, state__in=ACTIVE[:2],
                                expires_at__gt=timezone.now())
        return HttpResponse(bytes(job.release.image), content_type="application/octet-stream",
                            headers={"Content-Length": str(job.release.size), "Cache-Control": "no-store"})


class ProgressInput(serializers.Serializer):
    state = serializers.ChoiceField(choices=FirmwareJob.State.values[1:])
    progress = serializers.IntegerField(min_value=0, max_value=100)
    detail = serializers.CharField(max_length=160, allow_blank=True, required=False)


class OtaProgress(OtaView):
    @transaction.atomic
    def post(self, request, device_id, job_id):
        device = self.get_device(request, device_id)
        job = get_object_or_404(device.firmware_jobs.select_for_update(), pk=job_id)
        serializer = ProgressInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        new = serializer.validated_data
        state = FirmwareJob.State
        if job.state == new["state"] and (
            job.progress == new["progress"] or
            (job.state == FirmwareJob.State.DOWNLOADING and job.progress >= new["progress"])
        ):
            return Response(status=204)
        next_states = {
            state.QUEUED: {state.DOWNLOADING, state.FAILED},
            state.DOWNLOADING: {state.DOWNLOADING, state.REBOOTING, state.FAILED},
            state.REBOOTING: {state.CONFIRMED, state.ROLLED_BACK, state.FAILED},
        }
        if new["state"] not in next_states.get(job.state, set()):
            return Response({"detail": "Transition OTA désuète."}, status=409)
        if new["state"] == state.CONFIRMED and (
            device.firmware_build != job.release.build or new["progress"] != 100
        ):
            return Response({"detail": "La compilation attendue doit être confirmée par la carte."}, status=409)
        job.state = new["state"]
        job.progress = max(job.progress, new["progress"])
        job.detail = new.get("detail", "")
        job.save(update_fields=("state", "progress", "detail", "updated_at"))
        return Response(status=204)

