from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.actuators.models import Actuator, ActuatorCommand
from apps.facilities.models import Building, Space
from apps.iot.models import Device, Reading, Threshold
from apps.iot.services import key_digest
from apps.sensors.models import Measurement, Sensor


class IoTTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.building = Building.objects.create(name="Les pondeuses", livestock="CHICKENS", animal_count=12)
        cls.space = Space.objects.create(name="Aire principale", building=cls.building)
        cls.other = Space.objects.create(name="Isolement", building=cls.building)
        cls.relay = Actuator.objects.create(name="Ventilation", actuator_type="FAN", space=cls.space)
        cls.device = Device.objects.create(
            identifier="ESP32-01", key_digest=key_digest("test-device-key"), space=cls.space, actuator=cls.relay
        )
        cls.other_device = Device.objects.create(
            identifier="ESP32-02", key_digest=key_digest("another-test-key"), space=cls.other
        )
        cls.operator = get_user_model().objects.create_user(username="operator")
        cls.operator.user_permissions.add(Permission.objects.get(codename="add_actuatorcommand"))
        cls.visitor = get_user_model().objects.create_user(username="visitor")

    def setUp(self):
        self.device_api = APIClient()
        self.device_api.credentials(HTTP_X_DEVICE_ID=self.device.identifier, HTTP_X_DEVICE_KEY="test-device-key")
        self.operator_api = APIClient()
        self.operator_api.force_login(self.operator)
        self.payload = {
            "device_id": self.device.identifier, "space_id": self.space.pk, "relay": "OFF",
            "temperature": 23.47, "humidity": 33.0, "pm1": 0.4, "pm25": 0.4,
            "pm4": 0.5, "pm10": 0.5, "voc": 69, "nox": 1, "co2": 508,
        }
        self.measurements = reverse("iot:measurements")
        self.manual = reverse("iot:manual", args=[self.relay.pk])
        self.next = reverse("iot:next", args=[self.device.identifier])

    def ack(self, command_id, **fields):
        url = reverse("iot:ack", args=[self.device.identifier, command_id])
        return self.device_api.post(url, fields, format="json")

    def test_ingestion_authenticates_device_and_tracks_all_fields(self):
        self.assertEqual(APIClient().post(self.measurements, self.payload, format="json").status_code, 401)
        response = self.device_api.post(self.measurements, self.payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["origin"], "SEN66")
        reading = Reading.objects.get()
        for field, value in self.payload.items():
            if field != "device_id":
                self.assertEqual(getattr(reading, field), value)
        self.device.refresh_from_db()
        self.assertTrue(self.device.online)
        self.assertEqual(self.device.current_relay, "OFF")

    def test_rejects_bad_key_wrong_device_and_unauthorized_space(self):
        self.assertEqual(self.device_api.post(self.measurements, {
            **self.payload, "space_id": self.other.pk,
        }, format="json").status_code, 403)
        self.assertEqual(self.device_api.get(reverse("iot:next", args=[self.other_device.identifier])).status_code, 403)
        self.device_api.credentials(HTTP_X_DEVICE_ID=self.device.identifier, HTTP_X_DEVICE_KEY="wrong")
        self.assertEqual(self.device_api.post(self.measurements, self.payload, format="json").status_code, 401)
        self.assertFalse(Reading.objects.exists())

    def test_validation_preserves_unavailable_channels_and_rejects_bad_values(self):
        for field, value in [("temperature", "NaN"), ("humidity", -0.01), ("co2", 508.5), ("relay", "YES")]:
            response = self.device_api.post(self.measurements, {**self.payload, field: value}, format="json")
            self.assertEqual(response.status_code, 400, (field, response.data))
        self.assertFalse(Reading.objects.exists())
        response = self.device_api.post(self.measurements, {**self.payload, "nox": None}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(Reading.objects.get().nox)

    def test_only_authorized_operator_can_queue_physical_command(self):
        self.assertEqual(APIClient().post(self.manual, {"command": "ON"}, format="json").status_code, 401)
        self.client.force_login(self.visitor)
        self.assertEqual(self.client.post(self.manual, {"command": "ON"}).status_code, 403)
        csrf = APIClient(enforce_csrf_checks=True)
        csrf.force_login(self.operator)
        self.assertEqual(csrf.post(self.manual, {"command": "ON"}).status_code, 403)
        self.assertEqual(self.operator_api.post(reverse("actuator-command-list"), {
            "actuator": self.relay.pk, "value": "ON",
        }, format="json").status_code, 400)
        self.assertFalse(ActuatorCommand.objects.exists())

    def test_pending_delivery_and_canonical_ack_are_idempotent(self):
        response = self.operator_api.post(self.manual, {"command": "ON"}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        command_id = response.data["id"]
        duplicate = self.operator_api.post(self.manual, {"command": "ON"}, format="json")
        self.assertEqual(duplicate.data["id"], command_id)
        self.assertEqual(self.operator_api.post(self.manual, {"command": "OFF"}, format="json").status_code, 409)
        self.assertEqual(self.ack(command_id, success=True, relay="ON").status_code, 404)
        for _ in range(2):
            command = self.device_api.get(self.next, {"relay": "OFF"}).data["command"]
            self.assertEqual(command["id"], command_id)
            self.assertEqual(command["status"], "PENDING")
            self.assertGreater(command["remaining_ms"], 0)
        self.assertEqual(self.ack(command_id, success=True, relay="OFF").status_code, 409)
        first = self.ack(command_id, success=True, relay="ON")
        retry = self.ack(command_id, success=True, relay="ON")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data["status"], "EXECUTED")
        self.assertEqual(first.data["acknowledged_at"], retry.data["acknowledged_at"])
        self.assertIsNone(self.device_api.get(self.next).data["command"])
        stop = self.operator_api.post(self.manual, {"command": "OFF"}, format="json")
        self.assertEqual(stop.status_code, 201)
        self.device_api.get(self.next)
        self.assertEqual(self.ack(stop.data["id"], success=True, relay="OFF").data["status"], "EXECUTED")
        self.device.refresh_from_db()
        self.assertEqual(self.device.current_relay, "OFF")

    def test_expired_and_failed_commands(self):
        response = self.operator_api.post(self.manual, {"command": "ON"}, format="json")
        command_id = response.data["id"]
        self.device_api.get(self.next)
        ActuatorCommand.objects.filter(dispatch_id=command_id).update(expires_at=timezone.now() - timedelta(seconds=1))
        poll = self.device_api.get(self.next)
        self.assertIsNone(poll.data["command"])
        self.assertEqual(self.ack(command_id, success=True, relay="ON").data["status"], "EXPIRED")
        response = self.operator_api.post(self.manual, {"command": "OFF"}, format="json")
        self.device_api.get(self.next)
        self.assertEqual(self.ack(response.data["id"], success=False, relay="ON").data["status"], "FAILED")

    def test_automatic_co2_mode_uses_hysteresis_and_dwell(self):
        Device.objects.filter(pk=self.device.pk).update(automatic=True, co2_on=1200, co2_off=900, dwell_seconds=60)
        self.assertEqual(self.operator_api.post(self.manual, {"command": "OFF"}, format="json").status_code, 409)
        for co2 in (800, 1050, 1300, 1400):
            response = self.device_api.post(self.measurements, {**self.payload, "co2": co2}, format="json")
            self.assertEqual(response.status_code, 201)
        command = self.device.commands.get()
        self.assertTrue(command.automatic)
        self.assertEqual(command.value, "ON")
        self.device_api.get(self.next)
        self.ack(command.dispatch_id, success=True, relay="ON")
        self.device_api.post(self.measurements, {**self.payload, "co2": 800, "relay": "ON"}, format="json")
        self.assertEqual(self.device.commands.count(), 1)
        past = timezone.now() - timedelta(seconds=65)
        self.device.commands.update(requested_at=past, acknowledged_at=past)
        self.device_api.post(self.measurements, {**self.payload, "co2": 1000, "relay": "ON"}, format="json")
        self.assertEqual(self.device.commands.count(), 1)
        self.device_api.post(self.measurements, {**self.payload, "co2": 800, "relay": "ON"}, format="json")
        self.assertEqual(self.device.commands.first().value, "OFF")

    def test_delayed_ack_does_not_block_measurements_in_automatic_mode(self):
        Device.objects.filter(pk=self.device.pk).update(automatic=True, co2_on=1200, co2_off=900, dwell_seconds=30)
        self.device_api.post(self.measurements, {**self.payload, "co2": 1300}, format="json")
        self.device_api.get(self.next)
        self.device.commands.update(requested_at=timezone.now() - timedelta(seconds=35))
        response = self.device_api.post(self.measurements, {
            **self.payload, "co2": 800, "relay": "ON",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.device.commands.count(), 1)
        self.assertEqual(self.device.readings.count(), 2)

    def test_dashboard_and_history_keep_sources_separate(self):
        sensor = Sensor.objects.create(
            name="Thermomètre simulation", sensor_type="TEMPERATURE", space=self.space,
            minimum_threshold=0, maximum_threshold=70,
        )
        Measurement.objects.create(sensor=sensor, value=30, origin=Measurement.Origin.SIMULATED)
        Threshold.objects.create(building=self.building, metric="co2", warning=450, critical=500)
        self.device_api.post(self.measurements, self.payload, format="json")
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.context["totals"]["CHICKENS"], 12)
        self.assertEqual(response.context["connected_sensors"], 1)
        self.assertContains(response, "Critique")
        self.assertNotContains(response, "Thermomètre simulation")
        simulated = self.client.get(reverse("dashboard:home"), {"source": "simulated"})
        self.assertContains(simulated, "Thermomètre simulation")
        self.assertNotContains(simulated, "Conditions actuelles")
        history = self.client.get(reverse("iot:history"))
        self.assertContains(history, self.device.identifier)
        self.assertNotContains(history, "Thermomètre simulation")
        for url in (reverse("iot:livestock", args=["poules"]), reverse("iot:livestock", args=["chevres"]),
                    reverse("sensors:sensor-list"), reverse("actuators:actuator-list"), reverse("iot:settings")):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_chart_periods_use_available_physical_readings(self):
        self.device_api.post(self.measurements, self.payload, format="json")
        values = {key: value for key, value in self.payload.items() if key not in ("device_id", "space_id")}
        now = timezone.now()
        for minutes, temperature in ((5, 22), (1, 20), (3 * 24 * 60, 18)):
            Reading.objects.create(
                device=self.device, space=self.space, received_at=now - timedelta(minutes=minutes),
                **{**values, "temperature": temperature},
            )
        url = reverse("dashboard:home")
        day = self.client.get(url, {"period": "24h"}).context["physical_chart"]["points"]
        week = self.client.get(url, {"period": "7d"}).context["physical_chart"]["points"]
        self.assertEqual([value for _, value in day if value is not None], [22, 20, 23.47])
        self.assertEqual(min(value for _, value in week if value is not None), 18)

    def test_provision_and_key_rotation(self):
        output = StringIO()
        call_command("provision_esp32", "ESP32-NEW", space=self.other.pk, stdout=output)
        key = output.getvalue().splitlines()[-1].split()[-1]
        new_device = Device.objects.get(identifier="ESP32-NEW")
        self.assertEqual(new_device.key_digest, key_digest(key))
        next_url = reverse("iot:next", args=[new_device.identifier])

        def poll(secret):
            return APIClient().get(next_url, HTTP_X_DEVICE_ID=new_device.identifier, HTTP_X_DEVICE_KEY=secret)

        self.assertEqual(poll(key).status_code, 200)
        rotated = StringIO()
        call_command("provision_esp32", new_device.identifier, rotate=True, stdout=rotated)
        self.assertEqual(poll(key).status_code, 401)
        self.assertEqual(poll(rotated.getvalue().splitlines()[-1].split()[-1]).status_code, 200)

    def test_only_device_manager_can_configure_automatic_mode(self):
        url = reverse("iot:device-edit", args=[self.device.pk])
        payload = {"automatic": "on", "co2_on": 1200, "co2_off": 900, "dwell_seconds": 60}
        self.client.force_login(self.operator)
        self.assertEqual(self.client.post(url, payload).status_code, 403)
        self.operator.user_permissions.add(Permission.objects.get(codename="change_device"))
        invalid = self.client.post(url, {**payload, "co2_off": 1300})
        self.assertTrue(invalid.context["form"].errors)
        self.assertRedirects(self.client.post(url, payload), reverse("iot:settings"))
        self.device.refresh_from_db()
        self.assertTrue(self.device.automatic)
        self.assertEqual(self.device.co2_off, 900)

    def test_attached_relay_is_archived_instead_of_deleted(self):
        from apps.facilities.services import archive_or_delete

        self.assertFalse(archive_or_delete(self.relay))
        self.relay.refresh_from_db()
        self.assertFalse(self.relay.is_active)

