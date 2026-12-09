from ipaddress import IPv4Address
from socketserver import ThreadingMixIn

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.servers.basehttp import WSGIRequestHandler, WSGIServer
from django.core.wsgi import get_wsgi_application
from django.urls import Resolver404, resolve


DEVICE_ROUTES = {
    "iot:measurements": "POST",
    "iot:next": "GET",
    "iot:ack": "POST",
}


class Esp32Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def device_api(application):
    def serve(environ, start_response):
        try:
            match = resolve(environ["PATH_INFO"])
        except Resolver404:
            match = None

        if match and DEVICE_ROUTES.get(match.view_name) == environ["REQUEST_METHOD"]:
            return application(environ, start_response)

        body = b'{"detail":"Not found."}'
        start_response("404 Not Found", [
            ("Content-Type", "application/json"),
            ("Content-Length", str(len(body))),
        ])
        return [body]

    return serve


class Command(BaseCommand):
    help = "Écoute sur l’adresse IP du Wi-Fi pour les échanges entre SmartFarm et les ESP32."

    def add_arguments(self, parser):
        parser.add_argument("address", help="Adresse IPv4 du PC sur le réseau de l’ESP32.")
        parser.add_argument("--port", type=int, default=8000)

    def handle(self, address, port, **options):
        try:
            address = IPv4Address(address)
        except ValueError as error:
            raise CommandError("Indiquez l’adresse IPv4 du PC affichée par ipconfig.") from error
        if address.is_unspecified or address.is_loopback or address.is_multicast:
            raise CommandError("Indiquez l’adresse IPv4 de l’interface Wi-Fi du PC.")
        if not 1 <= port <= 65535:
            raise CommandError("Le port doit être compris entre 1 et 65535.")

        host = str(address)
        settings.ALLOWED_HOSTS = [*settings.ALLOWED_HOSTS, host]
        try:
            with Esp32Server((host, port), WSGIRequestHandler) as server:
                server.set_app(device_api(get_wsgi_application()))
                self.stdout.write(f"API ESP32 active sur http://{host}:{port}")
                self.stdout.flush()
                server.serve_forever()
        except KeyboardInterrupt:
            return
        except OSError as error:
            raise CommandError(f"Impossible d’écouter sur {host}:{port}. {error}") from error
