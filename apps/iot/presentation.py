from datetime import timedelta
from math import ceil

from django.db.models import Sum
from django.utils import timezone

from apps.actuators.models import Actuator, ActuatorCommand
from apps.facilities.models import Building
from apps.iot.models import Device, FRESHNESS, METRICS, Reading, Threshold
from apps.iot.services import expire_commands

PERIODS = {"24h": timedelta(hours=24), "7d": timedelta(days=7)}
LEVELS = {"unconfigured": ("Sans seuil", 0), "normal": ("Normal", 1),
          "warning": ("Attention", 2), "critical": ("Critique", 3),
          "unavailable": ("Données indisponibles", -1)}


def active_devices():
    return Device.objects.filter(
        enabled=True, space__is_active=True, space__building__is_active=True
    ).select_related("space__building", "actuator").order_by("identifier")


def reading_cards(reading):
    limits = {}
    if reading:
        for threshold in Threshold.objects.filter(building_id=reading.space.building_id):
            limits.setdefault(threshold.metric, []).append(threshold)
    cards = []
    for name, (label, unit, _, _) in METRICS.items():
        value = getattr(reading, name, None)
        rules = limits.get(name, ())
        level = "unavailable" if value is None else ("normal" if rules else "unconfigured")
        if value is not None:
            for rule in rules:
                compared = -value if rule.low else value
                warning = -rule.warning if rule.low else rule.warning
                critical = -rule.critical if rule.low else rule.critical
                candidate = "critical" if compared >= critical else ("warning" if compared >= warning else "normal")
                if LEVELS[candidate][1] > LEVELS[level][1]:
                    level = candidate
        cards.append({"metric": name, "label": label, "unit": unit, "value": value,
                      "level": level, "status": LEVELS[level][0]})
    return cards


def device_summary(device, *, include_stale=False):
    if device is None:
        return {"device": None, "cards": reading_cards(None), "air": "Données indisponibles"}
    reading = device.readings.select_related("space__building").first()
    fresh = bool(device.online and reading and reading.received_at >= timezone.now() - FRESHNESS)
    cards = reading_cards(reading if fresh or include_stale else None)
    air_cards = [card for card in cards if card["metric"] not in ("temperature", "humidity")]
    ranked = max(air_cards, key=lambda card: LEVELS[card["level"]][1])
    return {"device": device, "reading": reading, "fresh": fresh, "cards": cards, "air": ranked["status"]}


def livestock_totals():
    counts = Building.objects.filter(is_active=True).values("livestock").annotate(total=Sum("animal_count"))
    return {item["livestock"]: item["total"] for item in counts}


def select_device(devices, identifier):
    return next((device for device in devices if device.identifier == identifier), None) or (
        devices[0] if devices else None
    )


def relay_rows(devices=None):
    expire_commands(timezone.now())
    if devices is None:
        devices = Device.objects.select_related("space__building", "actuator").exclude(actuator=None)
    rows = []
    for device in devices:
        if device.actuator_id:
            rows.append({"device": device, "actuator": device.actuator,
                         "command": device.commands.first(),
                         "available": device.enabled and device.actuator.is_active
                         and device.actuator.space_id == device.space_id
                         and device.space.is_active and device.space.building.is_active})
    return rows


def legacy_actuators():
    actuators = list(Actuator.objects.select_related("space__building").exclude(iot_device__isnull=False))
    for actuator in actuators:
        actuator.latest_command = actuator.commands.first()
    return actuators


def series(queryset, metric, start, end):
    readings = queryset.filter(received_at__range=(start, end)).order_by("received_at")
    available = readings.filter(**{f"{metric}__isnull": False})
    first = available.values_list("received_at", flat=True).first()
    if first is None:
        return []
    last = available.values_list("received_at", flat=True).last()

    # Zoom to the recorded span so a short demo spreads across the plot.
    start = first - timedelta(seconds=1.5)
    end = last + timedelta(seconds=1.5)
    duration = (end - start).total_seconds()
    count = min(144, max(2, ceil(duration / 3)))
    bucket_width = duration / count
    buckets = {}
    points = readings.values_list("received_at", metric)
    for time, value in points.iterator():
        if not start <= time <= end:
            continue
        bucket = min(count - 1, int((time - start).total_seconds() / bucket_width))
        if value is not None:
            total, samples = buckets.get(bucket, (0, 0))
            buckets[bucket] = (total + value, samples + 1)
    return [
        [(start + timedelta(seconds=(i + 0.5) * bucket_width)).isoformat(),
         round(buckets[i][0] / buckets[i][1], 2) if i in buckets else None]
        for i in range(count)
    ]


def dashboard_live(request):
    devices = list(active_devices())
    selected = select_device(devices, request.GET.get("device"))
    return {
        "devices": devices,
        "connected_sensors": sum(
            1 for device in devices if device.online and device.readings.filter(
                received_at__gte=timezone.now() - FRESHNESS
            ).exists()
        ),
        "summary": device_summary(selected),
        "relays": relay_rows(devices),
    }


def chart_context(request, device):
    metric = request.GET.get("metric", "temperature")
    if metric not in METRICS:
        metric = "temperature"
    period = request.GET.get("period", "24h")
    if period not in PERIODS:
        period = "24h"
    now = timezone.now()
    points = series(Reading.objects.filter(device=device), metric, now - PERIODS[period], now) if device else []
    return {"metric": metric, "period": period, "metrics": METRICS, "points": points,
            "chart_unit": METRICS[metric][1], "chart_label": METRICS[metric][0]}

