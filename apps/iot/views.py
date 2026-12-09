from django.contrib.auth.decorators import permission_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.forms import modelform_factory
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.actuators.models import ActuatorCommand
from apps.facilities.models import Building
from apps.iot.models import Device, Reading, Threshold
from apps.iot.models import METRICS
from apps.iot.presentation import active_devices, dashboard_live, device_summary, relay_rows
from apps.iot.services import locked_device

ThresholdForm = modelform_factory(Threshold, fields=("building", "metric", "low", "warning", "critical"))
DeviceForm = modelform_factory(Device, fields=("automatic", "co2_on", "co2_off", "dwell_seconds"))
LIVESTOCK = {"poules": Building.Livestock.CHICKENS, "chevres": Building.Livestock.GOATS}


def livestock(request, kind):
    if kind not in LIVESTOCK:
        raise Http404
    animal = LIVESTOCK[kind]
    buildings = Building.objects.filter(livestock=animal).prefetch_related(
        "spaces__sensors", "spaces__actuators"
    )
    devices = list(active_devices().filter(space__building__livestock=animal))
    sections = [
        {"building": building, "summaries": [device_summary(device) for device in devices
                                             if device.space.building_id == building.pk]}
        for building in buildings
    ]
    return render(request, "iot/livestock.html", {"label": animal.label, "sections": sections})


def history(request):
    readings = Reading.objects.select_related("device", "space__building")
    devices = Device.objects.order_by("identifier")
    buildings = Building.objects.all()
    building = request.GET.get("building", "")
    device = request.GET.get("device", "")
    if building:
        readings = readings.filter(space__building_id=building) if building.isdecimal() and len(building) <= 18 else readings.none()
    if device:
        readings = readings.filter(device__identifier=device)
    pages = Paginator(readings, 25)
    return render(request, "iot/history.html", {
        "page_obj": pages.get_page(request.GET.get("page")), "devices": devices,
        "buildings": buildings, "selected_device": device, "selected_building": building, "metrics": METRICS,
    })


@require_http_methods(["GET", "POST"])
def settings_page(request):
    form = None
    if request.user.has_perm("iot.add_threshold"):
        form = ThresholdForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if form is None:
            raise PermissionDenied
        if form.is_valid():
            form.save()
            return redirect("iot:settings")
    return render(request, "iot/settings.html", {
        "thresholds": Threshold.objects.select_related("building").order_by("building__name", "metric", "low"),
        "devices": Device.objects.select_related("space__building", "actuator").order_by("identifier"),
        "form": form,
    })


@permission_required("iot.change_threshold", raise_exception=True)
@require_http_methods(["GET", "POST"])
def edit_threshold(request, threshold_id):
    threshold = get_object_or_404(Threshold, pk=threshold_id)
    form = ThresholdForm(request.POST if request.method == "POST" else None, instance=threshold)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("iot:settings")
    return render(request, "iot/edit.html", {"form": form, "title": "Modifier un seuil"})


@permission_required("iot.change_device", raise_exception=True)
@require_http_methods(["GET", "POST"])
def edit_device(request, device_pk):
    device = get_object_or_404(Device, pk=device_pk)
    form = DeviceForm(instance=device)
    if request.method == "POST":
        with transaction.atomic():
            device = locked_device(device.pk)
            was_automatic = device.automatic
            form = DeviceForm(request.POST, instance=device)
            if form.is_valid():
                form.save()
                if was_automatic != device.automatic or form.changed_data:
                    # Commands already transmitted can still be acknowledged normally.
                    device.commands.filter(status=ActuatorCommand.Status.PENDING, delivered_at=None).update(
                        status=ActuatorCommand.Status.CANCELLED
                    )
                return redirect("iot:settings")
    return render(request, "iot/edit.html", {"form": form, "title": f"Ventilation · {device.identifier}"})


@never_cache
@require_http_methods(["GET"])
def snapshot(request):
    if request.GET.get("relays") == "only":
        return render(request, "iot/live.html", {"relays": relay_rows(), "relays_only": True})
    return render(request, "iot/live.html", {
        **dashboard_live(request), "relays_only": request.GET.get("relays") == "1",
    })

