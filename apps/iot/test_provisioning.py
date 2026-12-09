from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.actuators.models import Actuator, ActuatorCommand
from apps.facilities.models import Building, Space
from apps.iot import enrollment, services
from apps.iot.models import BuildingMembership, Device, Pairing, PairingRate, Reading


class ProvisioningTests(TestCase):
    identifier = "sf-012345abcdef"
    key = "a" * 64
    session = "b" * 32

    @classmethod
    def setUpTestData(cls):
        farm = Building.objects.create(name="Site A")
        other = Building.objects.create(name="Site B")
        cls.space = Space.objects.create(name="Zone A", building=farm)
        cls.other_space = Space.objects.create(name="Zone B", building=other)
        cls.actuator = Actuator.objects.create(name="Relais", actuator_type="FAN", space=cls.space)
        cls.owner = get_user_model().objects.create_user(username="responsable")
        cls.owner.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="iot", codename__in=("add_device", "view_device", "change_device", "delete_device")
        ))
        BuildingMembership.objects.create(user=cls.owner, building=farm)

    def setUp(self):
        self.http = APIClient()
        self.code = enrollment.issue(self.identifier, "Boîtier", self.space, self.owner)

    def pair(self, key=None, secure=True, identifier=None):
        return self.http.post(reverse("iot:pair"), {
            "identifier": identifier or self.identifier, "code": self.code,
            "key": key or self.key, "firmware": "1.0.0",
        }, format="json", secure=secure)

    def headers(self, session=None):
        return {
            "HTTP_X_DEVICE_ID": self.identifier, "HTTP_X_DEVICE_KEY": self.key,
            "HTTP_X_DEVICE_SESSION": session or self.session,
        }

    def heartbeat(self, session=None):
        return self.http.post(reverse("iot:heartbeat", args=[self.identifier]), {
            "session": session or self.session, "firmware": "1.0.0", "relay": "OFF",
        }, format="json", secure=True, **self.headers(session))

    def test_tls_pairing_idempotent_retry_and_scope(self):
        self.assertEqual(self.pair(secure=False).status_code, 403)
        self.assertEqual(self.pair(identifier="sf-abcd45cdef01").status_code, 403)
        self.assertEqual(self.pair().status_code, 200)
        self.assertEqual(self.pair().status_code, 200)
        self.assertEqual(self.pair(key="c" * 64).status_code, 403)
        device = Device.objects.get()
        self.assertEqual(device.key_digest, services.key_digest(self.key))
        self.assertFalse(device.online)
        self.assertEqual(self.heartbeat().status_code, 200)
        device.refresh_from_db()
        self.assertTrue(device.online)

    def test_expired_and_rate_limited_codes(self):
        Pairing.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.pair().status_code, 403)
        PairingRate.objects.exclude(bucket="global").update(count=15)
        self.assertEqual(self.pair().status_code, 429)
        self.assertFalse(Device.objects.exists())

    def test_session_change_cancels_old_command_and_revocation_keeps_readings(self):
        self.assertEqual(self.pair().status_code, 200)
        self.assertEqual(self.heartbeat().status_code, 200)
        device = Device.objects.get()
        device.actuator = self.actuator
        device.save(update_fields=["actuator"])
        command, _ = services.manual_command(device.pk, self.actuator.pk, "ON")
        self.assertEqual(self.heartbeat("c" * 32).status_code, 200)
        command.refresh_from_db()
        self.assertEqual(command.status, ActuatorCommand.Status.CANCELLED)
        stale = self.http.get(reverse("iot:next", args=[self.identifier]), secure=True, **self.headers())
        self.assertEqual(stale.status_code, 403)
        Reading.objects.create(device=device, space=self.space, relay="OFF", temperature=21)
        enrollment.revoke(device, archive=True)
        self.assertEqual(Reading.objects.count(), 1)
        self.assertEqual(self.heartbeat().status_code, 401)
        self.assertEqual(self.pair().status_code, 403)

    def test_scoped_pages_and_code_form(self):
        self.assertEqual(self.pair().status_code, 200)
        Device.objects.create(identifier="autre", space=self.other_space, key_digest="x")
        self.assertEqual(self.client.get(reverse("iot:devices")).status_code, 302)
        self.client.force_login(self.owner)
        response = self.client.get(reverse("iot:devices"), secure=True)
        self.assertContains(response, "Boîtier")
        self.assertNotContains(response, "autre")
        self.assertEqual(self.client.get(reverse("iot:device-detail", args=["autre"])).status_code, 404)
        data = {"identifier": "sf-aabbccddeeff", "name": "Nouveau", "space": self.other_space.pk}
        self.assertContains(self.client.post(reverse("iot:device-add"), data, secure=True), "Sélectionnez")
        data["space"] = self.space.pk
        response = self.client.post(reverse("iot:device-add"), data, secure=True)
        self.assertContains(response, "dix minutes")
        self.assertIn("no-store", response["Cache-Control"])

    @override_settings(SMARTFARM_PROTECTED=True)
    def test_protected_profile_blocks_legacy_surfaces(self):
        self.assertEqual(self.client.get(reverse("iot:health")).status_code, 403)
        self.assertEqual(self.client.get(reverse("iot:health"), secure=True).status_code, 200)
        self.client.force_login(self.owner)
        self.assertRedirects(self.client.get(reverse("dashboard:home"), secure=True), reverse("iot:devices"), fetch_redirect_response=False)
        self.assertEqual(self.client.get("/api/v1/buildings/", secure=True).status_code, 403)

    def test_renewal_replaces_key_and_blocks_expired_credentials(self):
        self.assertEqual(self.pair().status_code, 200)
        device = Device.objects.get()
        self.code = enrollment.issue(self.identifier, device.name, self.space, self.owner, device)
        self.assertEqual(self.heartbeat().status_code, 200)
        self.assertEqual(self.pair(key="d" * 64).status_code, 200)
        self.assertEqual(self.heartbeat().status_code, 401)
        self.key = "d" * 64
        self.assertEqual(self.heartbeat().status_code, 200)
        Device.objects.update(key_expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.heartbeat().status_code, 401)


    def test_access_management_requires_a_scoped_user_and_tls(self):
        self.assertEqual(self.pair().status_code, 200)
        url = reverse("iot:access-revoke", args=[self.identifier])
        self.assertEqual(self.http.post(url, {}, format="json", secure=True).status_code, 401)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, {}).status_code, 403)
        self.assertEqual(self.client.post(url, {}, secure=True).status_code, 204)
        self.assertEqual(self.heartbeat().status_code, 401)
