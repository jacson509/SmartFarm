import json
import re
import socket
import ssl
from ipaddress import IPv4Address
from pathlib import Path
from uuid import UUID

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, close_old_connections, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException

from apps.iot import services
from apps.iot.api import MeasurementInput
from apps.iot.models import Device
from apps.iot.transport import local_network

TOPIC = re.compile(r"^smartfarm/v1/devices/(sf-[0-9a-f]{12})/(telemetry|state)$")


def ingest_message(topic, payload, mode, *, retained=False, duplicate=False):
    match = TOPIC.fullmatch(topic)
    if not match or retained or len(payload) > 2048 or (duplicate and match[2] == "state"):
        return False
    message = json.loads(payload)
    if not isinstance(message, dict):
        return False
    device = Device.objects.filter(identifier=match[1], enabled=True, access_mode=mode,
                                   key_expires_at__gt=timezone.now()).first()
    if not device:
        return False
    if match[2] == "telemetry":
        data = MeasurementInput(data=message.get("measurement"))
        data.is_valid(raise_exception=True)
        values = dict(data.validated_data)
        if values.pop("device_id") != device.identifier or values.pop("space_id", device.space_id) != device.space_id:
            return False
        sample = UUID(str(message.get("sample_id")))
        services.ingest(device, device.space_id, values, sample_id=sample)
    else:
        relay = message.get("relay")
        if relay not in ("ON", "OFF"):
            return False
        with transaction.atomic():
            current = services.locked_device(device.pk, device.key_digest)
            if not services.device_available(current):
                return False
            services.report_contact(current, timezone.now(), relay)
    return True


class Command(BaseCommand):
    help = "Importe les événements MQTT des appareils autorisés."

    def add_arguments(self, parser):
        parser.add_argument("--config", required=True, type=Path)

    def handle(self, config, **options):
        try:
            from paho.mqtt import client as mqtt
        except ImportError as error:
            raise CommandError("Installez requirements-mqtt.txt dans l’environnement SmartFarm.") from error
        try:
            configuration = json.loads(config.read_text(encoding="utf-8"))
            host, mode = configuration["host"], configuration["mode"]
            network = local_network()
            port = int(configuration.get("port", 1883 if mode == "local" else 8883))
            if mode not in ("local", "secure") or not 1 <= port <= 65535:
                raise ValueError
            if configuration.get("publisher_acl_verified") is not True:
                raise CommandError("Confirmez les ACL MQTT par appareil dans la configuration privée.")
            if not settings.SMARTFARM_PROTECTED or (mode == "local") != bool(network):
                raise CommandError("Le mode MQTT doit correspondre au mode Django.")
            username, password = configuration["username"], configuration["password"]
            if not username or not password:
                raise CommandError("Un compte MQTT dédié est requis pour l’import en base.")
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, clean_session=True, protocol=mqtt.MQTTv311)
            client.username_pw_set(username, password)
            if mode == "secure":
                context = ssl.create_default_context(cafile=configuration["ca"])
                context.minimum_version = ssl.TLSVersion.TLSv1_2
                client.tls_set_context(context)
            else:
                addresses = {IPv4Address(item[4][0]) for item in socket.getaddrinfo(host, port, socket.AF_INET)}
                if len(addresses) != 1 or not all(address in network for address in addresses):
                    raise ValueError
                host = str(next(iter(addresses)))
        except (KeyError, OSError, TypeError, ValueError) as error:
            raise CommandError("Configuration MQTT invalide.") from error

        def connected(client, _data, _flags, reason, _properties):
            if not reason.is_failure:
                client.subscribe("smartfarm/v1/devices/+/telemetry", qos=1)
                client.subscribe("smartfarm/v1/devices/+/state", qos=1)
                self.stdout.write("MQTT connecté.")

        def received(_client, _data, message):
            close_old_connections()
            try:
                ingest_message(message.topic, message.payload, mode, retained=message.retain, duplicate=message.dup)
            except (APIException, DatabaseError, TypeError, ValueError):
                self.stderr.write("Événement MQTT refusé.")
            finally:
                close_old_connections()

        client.on_connect = connected
        client.on_message = received
        client.reconnect_delay_set(1, 30)
        client.connect_async(host, port, 15)
        try:
            client.loop_forever(retry_first_connection=True)
        except KeyboardInterrupt:
            client.disconnect()

