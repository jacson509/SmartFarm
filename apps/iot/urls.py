from django.urls import path

from apps.iot import api, device_views, ota, provisioning_api, views

app_name = "iot"

urlpatterns = [
    path("appareils/firmware/", ota.firmware_dashboard, name="firmware-dashboard"),
    path("api/v1/iot/devices/<slug:device_id>/ota/", ota.OtaOffer.as_view(), name="ota-offer"),
    path("api/v1/iot/devices/<slug:device_id>/ota/<int:job_id>/image/", ota.OtaImage.as_view(), name="ota-image"),
    path("api/v1/iot/devices/<slug:device_id>/ota/<int:job_id>/progress/", ota.OtaProgress.as_view(), name="ota-progress"),
    path("appareils/", device_views.devices, name="devices"),
    path("appareils/ajouter/", device_views.add, name="device-add"),
    path("appareils/<slug:identifier>/", device_views.detail, name="device-detail"),
    path("appareils/<slug:identifier>/commande/", device_views.command, name="device-command"),
    path("appareils/<slug:identifier>/gerer/", device_views.manage, name="device-manage"),
    path("api/v1/iot/devices/<slug:device_id>/access/revoke/", provisioning_api.AccessView.as_view(), {"action": "revoke"}, name="access-revoke"),
    path("api/v1/iot/devices/<slug:device_id>/access/renew/", provisioning_api.AccessView.as_view(), {"action": "renew"}, name="access-renew"),
    path("api/v1/iot/health/", provisioning_api.HealthView.as_view(), name="health"),
    path("api/v1/iot/pair/", provisioning_api.PairView.as_view(), name="pair"),
    path("api/v1/iot/devices/<slug:device_id>/heartbeat/", provisioning_api.HeartbeatView.as_view(), name="heartbeat"),
    path("elevages/<slug:kind>/", views.livestock, name="livestock"),
    path("historique/", views.history, name="history"),
    path("parametres/", views.settings_page, name="settings"),
    path("parametres/seuils/<int:threshold_id>/", views.edit_threshold, name="threshold-edit"),
    path("parametres/appareils/<int:device_pk>/", views.edit_device, name="device-edit"),
    path("actualisation/equipements/", views.snapshot, name="snapshot"),
    path("api/v1/iot/measurements/", api.MeasurementView.as_view(), name="measurements"),
    path("api/v1/iot/actuators/<int:actuator_id>/commands/", api.ManualCommandView.as_view(), name="manual"),
    path("api/v1/iot/devices/<slug:device_id>/commands/next/", api.NextCommandView.as_view(), name="next"),
    path("api/v1/iot/devices/<slug:device_id>/commands/<uuid:command_id>/ack/", api.AckView.as_view(), name="ack"),
]

