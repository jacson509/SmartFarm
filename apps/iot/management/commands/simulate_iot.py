import getpass
import json
import secrets
import ssl
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener

from django.core.management.base import BaseCommand, CommandError


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Command(BaseCommand):
    help = "Simule un nouvel ESP32, de l’association à l’accusé de réception des commandes."

    def add_arguments(self, parser):
        parser.add_argument("server")
        parser.add_argument("identifier")
        parser.add_argument("--ca", required=True)
        parser.add_argument("--cycles", type=int, default=10)
        parser.add_argument("--interval", type=float, default=2)
        parser.add_argument("--disconnect-at", type=int, default=-1)

    def handle(self, server, identifier, ca, cycles, interval, disconnect_at, **options):
        url = urlsplit(server)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.path not in ("", "/") or url.query or url.fragment:
            raise CommandError("Indiquez une adresse HTTPS SmartFarm sans chemin.")
        if not 1 <= cycles <= 300 or not 0 <= interval <= 90:
            raise CommandError("Choisissez de 1 à 300 cycles et un intervalle entre 0 et 90 s.")
        context = ssl.create_default_context(cafile=ca)
        opener = build_opener(HTTPSHandler(context=context), NoRedirect())
        origin = server.rstrip("/") + "/api/v1/iot/"
        identifier_path = "devices/" + identifier + "/"
        relay = "OFF"
        session = secrets.token_hex(16)
        key = secrets.token_hex(32)
        simulated_version = "1.0.0-sim"

        def exchange(path, payload=None, authenticated=True):
            headers = {"Accept": "application/json"}
            if authenticated:
                headers.update({"X-Device-ID": identifier, "X-Device-Key": key, "X-Device-Session": session})
            body = None
            if payload is not None:
                headers["Content-Type"] = "application/json"
                body = json.dumps(payload).encode()
            try:
                with opener.open(Request(origin + path, data=body, headers=headers), timeout=5) as response:
                    return json.load(response)
            except HTTPError as error:
                raise CommandError(f"L’API répond HTTP {error.code} pour {path}.") from None
            except (OSError, URLError, ValueError) as error:
                raise CommandError(f"Impossible de joindre l’API SmartFarm par HTTPS ({type(error).__name__}).") from None

        if exchange("health/", authenticated=False) != {"service": "SmartFarm", "provisioning": 1}:
            raise CommandError("Le serveur n’annonce pas le protocole SmartFarm.")
        code = getpass.getpass("Code d’association : ").strip()
        exchange("pair/", {"identifier": identifier, "code": code, "firmware": simulated_version, "key": key}, False)
        self.stdout.write("Appareil simulé associé par HTTPS.")
        for cycle in range(cycles):
            if cycle == disconnect_at:
                relay, session = "OFF", secrets.token_hex(16)
                self.stdout.write("Coupure simulée de 16 secondes.")
                time.sleep(16)
            exchange(identifier_path + "heartbeat/", {"session": session, "relay": relay, "firmware": simulated_version})
            exchange("measurements/", {
                "device_id": identifier, "relay": relay, "temperature": 22.5, "humidity": 58,
                "pm1": 0.5, "pm25": 0.7, "pm4": 0.8, "pm10": 1.1, "voc": 62, "nox": 3, "co2": 640,
            })
            command = exchange(identifier_path + "commands/next/?relay=" + relay)["command"]
            if command:
                relay = command["command"]
                exchange(identifier_path + "commands/" + command["id"] + "/ack/", {"relay": relay, "success": True})
            self.stdout.write(f"Cycle {cycle + 1}/{cycles} · mesure et heartbeat reçus · relais {relay}")
            if cycle + 1 < cycles:
                time.sleep(interval)
