import hashlib
import json
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.facilities.models import Building, Space
from apps.iot import enrollment, ota
from apps.iot.management.commands.run_iot_mqtt import ingest_message
from apps.iot.models import Device, FirmwareJob, FirmwareRelease, Reading
from apps.iot.services import key_digest


class DualTransportTests(TestCase):
    identifier = "sf-012345abcdef"
    key = "a" * 64
    session = "b" * 32

    def setUp(self):
        self.user = get_user_model().objects.create_superuser("admin-test", password="test")
        self.space = Space.objects.create(name="Pièce", building=Building.objects.create(name="Bâtiment"))
        self.client = APIClient()
        self.headers = {"HTTP_X_DEVICE_ID": self.identifier, "HTTP_X_DEVICE_KEY": self.key,
                        "HTTP_X_DEVICE_SESSION": self.session}

    def device(self, mode="secure"):
        return Device.objects.create(identifier=self.identifier, space=self.space, access_mode=mode,
                                     key_digest=key_digest(self.key), connection_session=self.session,
                                     key_expires_at=timezone.now() + timedelta(days=1),
                                     hardware_model=ota.BOARD, ota_capacity=ota.MAX_IMAGE, firmware_build=10100)

    @override_settings(SMARTFARM_PROTECTED=True, SMARTFARM_LOCAL_NETWORK="192.168.20.0/24")
    def test_local_pair_is_bound_to_mode_and_network(self):
        code = enrollment.issue(self.identifier, "Test", self.space, self.user, transport="local")
        body = {"identifier": self.identifier, "code": code, "key": self.key, "firmware": "1.1.0"}
        route = reverse("iot:pair")
        self.assertEqual(self.client.post(route, body, secure=True).status_code, 403)
        self.assertEqual(self.client.post(route, body, REMOTE_ADDR="192.168.21.44", format="json").status_code, 403)
        self.assertEqual(self.client.post(route, body, REMOTE_ADDR="192.168.20.44", format="json").status_code, 200)
        self.assertEqual(Device.objects.get(identifier=self.identifier).access_mode, "local")
        heartbeat = {"session": self.session, "relay": "OFF", "firmware": "1.1.0"}
        url = reverse("iot:heartbeat", args=[self.identifier])
        self.assertEqual(self.client.post(url, heartbeat, secure=True, format="json", **self.headers).status_code, 401)
        self.assertEqual(self.client.post(url, heartbeat, REMOTE_ADDR="192.168.20.44",
                                          format="json", **self.headers).status_code, 200)

    def test_mqtt_rest_share_an_idempotent_ingestion(self):
        device = self.device()
        measurement = dict.fromkeys(("temperature", "humidity", "pm1", "pm25", "pm4", "pm10", "voc", "nox"))
        measurement.update(device_id=device.identifier, co2=650, relay="OFF")
        sample_id = str(uuid4())
        topic = f"smartfarm/v1/devices/{device.identifier}/telemetry"
        message = json.dumps({"sample_id": sample_id, "measurement": measurement}).encode()
        self.assertTrue(ingest_message(topic, message, "secure"))
        self.assertTrue(ingest_message(topic, message, "secure", duplicate=True))
        self.assertFalse(ingest_message(topic, message, "local"))
        self.assertFalse(ingest_message(topic, message, "secure", retained=True))
        self.assertFalse(ingest_message("air/qualite/mesures", message, "secure"))
        result = self.client.post(reverse("iot:measurements"), measurement, secure=True, format="json",
                                  HTTP_X_SMARTFARM_SAMPLE=sample_id, **self.headers)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(Reading.objects.count(), 1)
        self.assertEqual(result.data["id"], Reading.objects.get().pk)

    def test_ota_signature_authorization_and_confirmation(self):
        openssl = shutil.which("openssl") or r"C:\msys64\ucrt64\bin\openssl.exe"
        if not Path(openssl).is_file():
            self.skipTest("OpenSSL indisponible")
        device = self.device()
        image = bytearray(256)
        image[0:2] = b"\xe9\x01"
        image[32:36] = b"\x32\x54\xcd\xab"
        data = bytes(image)
        with TemporaryDirectory() as directory:
            def key(name):
                private = str(Path(directory) / (name + ".key"))
                public = str(Path(directory) / (name + ".pem"))
                subprocess.run([openssl, "genpkey", "-algorithm", "EC", "-pkeyopt",
                                "ec_paramgen_curve:P-256", "-out", private], check=True, capture_output=True)
                subprocess.run([openssl, "pkey", "-in", private, "-pubout", "-out", public],
                               check=True, capture_output=True)
                return private, public
            signer, release_public = key("release")
            control, control_public = key("control")
            options = {
                "SMARTFARM_OPENSSL": openssl, "SMARTFARM_OTA_RELEASE_PUBLIC": release_public,
                "SMARTFARM_OTA_CONTROL_PRIVATE": control,
            }
            with override_settings(**options):
                candidate = FirmwareRelease(board=ota.BOARD, version="1.1.1", build=10101, size=len(data),
                                            sha256=hashlib.sha256(data).hexdigest())
                sig = subprocess.run([openssl, "dgst", "-sha256", "-sign", signer], check=True,
                                     input=ota.release_manifest(candidate), capture_output=True).stdout
                with self.assertRaisesRegex(ValueError, "Signature"):
                    ota.import_release(self.user, SimpleUploadedFile("test.bin", data[:-1] + b"x"),
                                       SimpleUploadedFile("test.sig", sig), "1.1.1", "10101")
                ota.import_release(self.user, SimpleUploadedFile("test.bin", data),
                                   SimpleUploadedFile("test.sig", sig), "1.1.1", "10101")
                release = FirmwareRelease.objects.get()
                self.assertEqual(self.client.get(reverse("iot:firmware-dashboard"), secure=True).status_code, 302)
                self.client.force_login(self.user)
                self.assertEqual(self.client.get(reverse("iot:firmware-dashboard"), secure=True).status_code, 200)
                job = ota.enqueue_release(self.user, device, release)
                challenge = "1" * 32
                url = reverse("iot:ota-offer", args=[device.identifier])
                self.assertEqual(self.client.get(url, {"challenge": challenge}, secure=True).status_code, 401)
                offer = self.client.get(url, {"challenge": challenge}, secure=True, **self.headers)
                self.assertEqual(offer.status_code, 200)
                authorization = Path(directory) / "authorization.sig"
                authorization.write_bytes(bytes.fromhex(offer.data["authorization"]))
                verify = [openssl, "dgst", "-sha256", "-verify", control_public, "-signature", str(authorization)]
                self.assertEqual(subprocess.run(verify, input=ota.job_manifest(device.identifier, job, challenge),
                                                capture_output=True).returncode, 0)
                self.assertNotEqual(subprocess.run(verify, input=ota.job_manifest(device.identifier, job, "2"*32),
                                                   capture_output=True).returncode, 0)
                image_url = reverse("iot:ota-image", args=[device.identifier, job.pk])
                self.assertEqual(self.client.get(image_url, secure=True, **self.headers).content, data)
                progress = reverse("iot:ota-progress", args=[device.identifier, job.pk])
                def post(state, percent):
                    return self.client.post(progress, {"state": state, "progress": percent},
                                            secure=True, format="json", **self.headers).status_code
                self.assertEqual(post("downloading", 5), 204)
                self.assertEqual(post("downloading", 40), 204)
                self.assertEqual(post("downloading", 5), 204)
                self.assertEqual(FirmwareJob.objects.get().progress, 40)
                self.assertEqual(post("rebooting", 95), 204)
                self.assertEqual(post("confirmed", 100), 409)
                Device.objects.filter(pk=device.pk).update(firmware_build=10101)
                self.assertEqual(post("confirmed", 100), 204)
                self.assertEqual(post("confirmed", 100), 204)
                self.assertEqual(FirmwareJob.objects.get().state, FirmwareJob.State.CONFIRMED)

