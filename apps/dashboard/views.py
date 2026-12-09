from django.shortcuts import render
from django.views.decorators.cache import never_cache

from apps.dashboard.data import PERIODS, get_chart_data, get_dashboard_counts, get_environment_data
from apps.iot.presentation import chart_context, dashboard_live, legacy_actuators, livestock_totals
from apps.sensors.models import Measurement


@never_cache
def dashboard(request):
    period = request.GET.get("period", "24h")
    if period not in PERIODS:
        period = "24h"
    source = request.GET.get("source", "physical")
    if source not in ("physical", "simulated", "legacy"):
        source = "physical"
    origin = Measurement.Origin.SIMULATED if source == "simulated" else Measurement.Origin.LEGACY
    latest_measurements = Measurement.objects.filter(origin=origin).select_related(
        "sensor__space__building",
    )[:10]
    live = dashboard_live(request)
    return render(request, "dashboard/dashboard.html", {
        **live,
        "counts": get_dashboard_counts(),
        "totals": livestock_totals(),
        "environment": get_environment_data(origin),
        "latest_measurements": latest_measurements,
        "actuators": legacy_actuators(),
        "chart_data": get_chart_data(period, origin),
        "physical_chart": chart_context(request, live["summary"]["device"]),
        "selected_period": period,
        "source": source,
    })
