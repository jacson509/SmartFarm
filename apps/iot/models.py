from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

METRICS = {
    "temperature": ("Température", "°C", -50, 100),
    "humidity": ("Humidité", "%", 0, 100),
    "pm1": ("PM1.0", "µg/m³", 0, 6553.4),
    "pm25": ("PM2.5", "µg/m³", 0, 6553.4),
    "pm4": ("PM4.0", "µg/m³", 0, 6553.4),
    "pm10": ("PM10", "µg/m³", 0, 6553.4),
    "voc": ("VOC Index", "", 0, 500),
    "nox": ("NOx Index", "", 0, 500),
    "co2": ("CO₂", "ppm", 1, 65534),
}
FRESHNESS = timedelta(seconds=15)


class Device(models.Model):
    identifier = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=100, blank=True)
    kind = models.CharField(max_length=24, default="ESP32-SEN66", editable=False)
    firmware = models.CharField(max_length=32, blank=True)
    access_mode = models.CharField(max_length=6, default="secure", editable=False)
    hardware_model = models.CharField(max_length=24, blank=True, editable=False)
    ota_capacity = models.PositiveIntegerField(default=0, editable=False)
    firmware_build = models.PositiveIntegerField(default=0, editable=False)
    key_digest = models.CharField(max_length=64, editable=False)
    key_expires_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    connection_session = models.CharField(max_length=32, blank=True, editable=False)
    space = models.ForeignKey("facilities.Space", on_delete=models.PROTECT, related_name="iot_devices")
    actuator = models.OneToOneField(
        "actuators.Actuator", on_delete=models.PROTECT, related_name="iot_device", null=True, blank=True
    )
    enabled = models.BooleanField(default=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    relay = models.CharField(max_length=3, blank=True)
    relay_reported_at = models.DateTimeField(null=True, blank=True)
    automatic = models.BooleanField("mode automatique", default=False)
    co2_on = models.PositiveIntegerField("CO₂ d’activation (ppm)", null=True, blank=True)
    co2_off = models.PositiveIntegerField("CO₂ d’arrêt (ppm)", null=True, blank=True)
    dwell_seconds = models.PositiveIntegerField(
        "intervalle minimal entre les commandes (s)", default=60, validators=[MinValueValidator(30)]
    )

    @property
    def display_name(self):
        return self.name or self.identifier

    @property
    def access_expired(self):
        return bool(self.key_expires_at and self.key_expires_at <= timezone.now())

    @property
    def online(self):
        return bool(
            self.enabled and not self.access_expired and self.space.is_active and self.space.building.is_active
            and self.last_seen_at and self.last_seen_at >= timezone.now() - FRESHNESS
        )

    @property
    def current_relay(self):
        if self.online and self.relay_reported_at and self.relay_reported_at >= timezone.now() - FRESHNESS:
            return self.relay
        return ""

    def clean(self):
        if self.actuator_id and self.actuator.space_id != self.space_id:
            raise ValidationError({"actuator": "Choisissez un actionneur du même espace."})
        if self.automatic and not self.actuator_id:
            raise ValidationError({"automatic": "Associez d’abord un relais à cet ESP32."})
        if self.automatic or self.co2_on is not None or self.co2_off is not None:
            if not self.co2_on or not self.co2_off or not 1 <= self.co2_off < self.co2_on <= 65534:
                raise ValidationError({"co2_off": "Entrez deux seuils valides, avec arrêt inférieur à activation."})

    def __str__(self):
        return self.identifier


class BuildingMembership(models.Model):
    user = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="iot_memberships")
    building = models.ForeignKey("facilities.Building", on_delete=models.CASCADE, related_name="iot_memberships")

    class Meta:
        constraints = [models.UniqueConstraint(fields=("user", "building"), name="iot_user_building")]


class Pairing(models.Model):
    identifier = models.SlugField(max_length=64, unique=True)
    code_digest = models.CharField(max_length=64)
    transport = models.CharField(max_length=6, default="secure")
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True)
    name = models.CharField(max_length=100, blank=True)
    space = models.ForeignKey("facilities.Space", on_delete=models.CASCADE)
    issued_by = models.ForeignKey("auth.User", on_delete=models.CASCADE)
    target = models.ForeignKey(Device, on_delete=models.CASCADE, null=True, related_name="+")
    claimed_device = models.ForeignKey(Device, on_delete=models.CASCADE, null=True, related_name="+")


class PairingRate(models.Model):
    bucket = models.CharField(max_length=64, primary_key=True)
    minute = models.PositiveBigIntegerField()
    count = models.PositiveIntegerField()


class Reading(models.Model):
    device = models.ForeignKey(Device, on_delete=models.PROTECT, related_name="readings")
    space = models.ForeignKey("facilities.Space", on_delete=models.PROTECT, related_name="sen66_readings")
    received_at = models.DateTimeField(default=timezone.now)
    sample_id = models.UUIDField(null=True, editable=False)
    relay = models.CharField(max_length=3)
    temperature = models.FloatField(null=True)
    humidity = models.FloatField(null=True)
    pm1 = models.FloatField(null=True)
    pm25 = models.FloatField(null=True)
    pm4 = models.FloatField(null=True)
    pm10 = models.FloatField(null=True)
    voc = models.FloatField(null=True)
    nox = models.FloatField(null=True)
    co2 = models.PositiveIntegerField(null=True)

    class Meta:
        ordering = ("-received_at", "-pk")
        indexes = [models.Index(fields=("device", "-received_at"), name="sen66_device_date_idx")]
        constraints = [
            models.UniqueConstraint(fields=("device", "sample_id"), name="iot_reading_device_sample"),
        ]


class Threshold(models.Model):
    building = models.ForeignKey("facilities.Building", on_delete=models.PROTECT, related_name="air_thresholds")
    metric = models.CharField("mesure", max_length=12, choices=[(key, item[0]) for key, item in METRICS.items()])
    warning = models.FloatField("seuil d’attention")
    critical = models.FloatField("seuil critique")
    low = models.BooleanField("seuils bas", default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("building", "metric", "low"), name="unique_environment_threshold"),
        ]

    def clean(self):
        if self.metric not in METRICS or self.warning is None or self.critical is None:
            return
        _, _, minimum, maximum = METRICS[self.metric]
        if not (minimum <= self.warning <= maximum and minimum <= self.critical <= maximum):
            raise ValidationError("Les seuils doivent respecter la plage technique de la mesure.")
        if (self.low and self.critical >= self.warning) or (not self.low and self.critical <= self.warning):
            raise ValidationError("Le seuil critique doit aller au-delà du seuil d’attention.")



class FirmwareRelease(models.Model):
    board = models.CharField(max_length=24)
    version = models.CharField(max_length=32)
    build = models.PositiveIntegerField()
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    signature = models.BinaryField(editable=False)
    image = models.BinaryField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey("auth.User", on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("board", "build"), name="iot_firmware_unique_build"),
        ]


class FirmwareJob(models.Model):
    class State(models.TextChoices):
        QUEUED = "queued", "En attente"
        DOWNLOADING = "downloading", "Téléchargement"
        REBOOTING = "rebooting", "Redémarrage"
        CONFIRMED = "confirmed", "Vérifiée"
        FAILED = "failed", "Échec"
        ROLLED_BACK = "rolled_back", "Version précédente restaurée"

    device = models.ForeignKey(Device, on_delete=models.PROTECT, related_name="firmware_jobs")
    release = models.ForeignKey(FirmwareRelease, on_delete=models.PROTECT)
    requested_by = models.ForeignKey("auth.User", on_delete=models.PROTECT)
    expires_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)
    state = models.CharField(max_length=12, choices=State.choices, default=State.QUEUED)
    rollback = models.BooleanField(default=False)
    progress = models.PositiveSmallIntegerField(default=0)
    detail = models.CharField(max_length=160, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("device",), condition=models.Q(state__in=("queued", "downloading", "rebooting")),
                name="iot_one_active_firmware_job",
            ),
        ]
