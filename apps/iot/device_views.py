from apps.iot.transport import request_mode
import re

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from rest_framework.exceptions import APIException

from apps.actuators.models import Actuator
from apps.facilities.models import Space
from apps.iot import enrollment
from apps.iot.models import Device, METRICS, Pairing
from apps.iot.presentation import reading_cards
from apps.iot.scope import buildings_for
from apps.iot.services import locked_device, manual_command

IDENTIFIER = r"sf-[0-9a-f]{12}"


def scoped_devices(user):
    return Device.objects.filter(space__building__in=buildings_for(user)).select_related("space__building", "actuator")


def user_spaces(user):
    return Space.objects.filter(
        is_active=True, building__is_active=True, building__in=buildings_for(user)
    ).select_related("building").order_by("building__name", "name")


class SpaceChoice(forms.ModelChoiceField):
    def label_from_instance(self, space):
        return f"{space.building.name} / {space.name}"


class AddForm(forms.Form):
    identifier = forms.RegexField(IDENTIFIER + r"\Z", label="Identifiant de l’appareil", max_length=15)
    name = forms.CharField(label="Nom", max_length=100)
    space = SpaceChoice(queryset=Space.objects.none(), label="Bâtiment et espace")

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["space"].queryset = user_spaces(user)


class EditForm(forms.ModelForm):
    space = SpaceChoice(queryset=Space.objects.none(), label="Bâtiment et espace")

    class Meta:
        model = Device
        fields = ("name", "space", "actuator")
        labels = {"name": "Nom", "actuator": "Relais associé"}

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        spaces = user_spaces(user)
        self.fields["space"].queryset = spaces
        self.fields["actuator"].queryset = Actuator.objects.filter(space__in=spaces, is_active=True)


def code_page(request, identifier, code):
    return render(request, "iot/device_code.html", {
        "identifier": identifier, "code": code,
        "server_url": request.build_absolute_uri("/").rstrip("/"),
    })


@login_required
@permission_required("iot.view_device", raise_exception=True)
@require_GET
def devices(request):
    records = list(scoped_devices(request.user).filter(archived_at__isnull=True).order_by("identifier"))
    online = sum(device.online for device in records)
    return render(request, "iot/devices.html", {
        "devices": records, "online": online, "offline": len(records) - online,
        "attention": sum(
            not device.enabled or device.access_expired or not device.last_seen_at
            or not device.space.is_active or not device.space.building.is_active for device in records
        ),
        "archived": scoped_devices(request.user).filter(archived_at__isnull=False),
    })


@login_required
@permission_required("iot.add_device", raise_exception=True)
@never_cache
@require_http_methods(["GET", "POST"])
def add(request):
    form = AddForm(request.user, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        if request_mode(request) is None:
            form.add_error(None, "Ouvrez SmartFarm en HTTPS pour générer un code.")
        else:
            try:
                code = enrollment.issue(**form.cleaned_data, actor=request.user, transport=request_mode(request))
            except APIException as error:
                form.add_error(None, error.detail)
            else:
                return code_page(request, form.cleaned_data["identifier"], code)
    return render(request, "iot/device_form.html", {"form": form, "title": "Ajouter un appareil"})


@login_required
@permission_required("iot.view_device", raise_exception=True)
@require_GET
def detail(request, identifier):
    device = get_object_or_404(scoped_devices(request.user), identifier=identifier)
    readings = device.readings.filter(space__building__in=buildings_for(request.user)).select_related("space__building")
    latest = readings.first()
    pages = Paginator(readings, 20)
    return render(request, "iot/device_detail.html", {
        "device": device, "metrics": METRICS, "cards": reading_cards(latest) if latest else [],
        "readings": pages.get_page(request.GET.get("page")),
        "commands": device.commands.filter(
            actuator__space__building__in=buildings_for(request.user)
        ).order_by("-requested_at")[:10],
    })


@login_required
@permission_required("iot.change_device", raise_exception=True)
@never_cache
@require_http_methods(["GET", "POST"])
def manage(request, identifier):
    device = get_object_or_404(scoped_devices(request.user), identifier=identifier)
    action = request.POST.get("action") or request.GET.get("action") or "edit"
    labels = {"edit": "Modifier l’appareil", "renew": "Renouveler l’accès",
              "revoke": "Révoquer l’accès", "archive": "Désassocier l’appareil"}
    if action not in labels:
        raise PermissionDenied
    if action == "archive" and not request.user.has_perm("iot.delete_device"):
        raise PermissionDenied
    form = None
    if request.method == "POST":
        with transaction.atomic():
            device = locked_device(device.pk)
            if not buildings_for(request.user).filter(pk=device.space.building_id).exists():
                raise PermissionDenied
            if action == "edit":
                old_location = (device.space_id, device.actuator_id)
                form = EditForm(request.user, request.POST, instance=device)
                if form.is_valid():
                    changed = old_location != (device.space_id, device.actuator_id)
                    if changed:
                        enrollment.stop_commands(device)
                        device.last_seen_at = device.relay_reported_at = None
                        device.relay = device.connection_session = ""
                        Pairing.objects.filter(target=device).delete()
                        Pairing.objects.filter(identifier=device.identifier).delete()
                    form.save()
                    messages.success(request, "Appareil mis à jour.")
                    return redirect("iot:device-detail", identifier=device.identifier)
            elif action == "renew":
                if request_mode(request) is None:
                    messages.error(request, "Ouvrez SmartFarm en HTTPS pour générer un code.")
                else:
                    destination = request.POST.get("hardware_id", "").strip() or device.identifier
                    if re.fullmatch(IDENTIFIER, destination):
                        try:
                            code = enrollment.issue(destination, device.name, device.space, request.user, device)
                        except APIException as error:
                            messages.error(request, str(error.detail))
                        else:
                            return code_page(request, destination, code)
                    else:
                        messages.error(request, "Saisissez l’identifiant affiché par le portail de l’appareil.")
            else:
                enrollment.revoke(device, archive=action == "archive")
                messages.success(request, "Accès retiré. Les mesures historiques sont conservées.")
                return redirect("iot:devices")
    if action == "edit" and form is None:
        form = EditForm(request.user, instance=device)
    return render(request, "iot/device_form.html", {
        "device": device, "action": action, "form": form, "title": labels[action],
        "legacy": not re.fullmatch(IDENTIFIER, device.identifier),
    })


@login_required
@permission_required("actuators.add_actuatorcommand", raise_exception=True)
@require_POST
def command(request, identifier):
    device = get_object_or_404(scoped_devices(request.user), identifier=identifier)
    value = request.POST.get("command")
    if value not in ("ON", "OFF"):
        raise PermissionDenied
    with transaction.atomic():
        device = locked_device(device.pk)
        if not buildings_for(request.user).filter(pk=device.space.building_id).exists():
            raise PermissionDenied
        if not device.online:
            messages.error(request, "L’appareil est hors ligne.")
        else:
            try:
                manual_command(device.pk, device.actuator_id, value)
            except APIException as error:
                messages.error(request, str(error.detail))
            else:
                messages.success(request, "Commande envoyée. Vérifiez l’état rapporté par l’appareil.")
    return redirect("iot:device-detail", identifier=identifier)
