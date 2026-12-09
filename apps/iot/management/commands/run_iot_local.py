from ipaddress import IPv4Address

from django.conf import settings
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.management.base import BaseCommand, CommandError
from django.core.servers.basehttp import WSGIRequestHandler
from django.core.wsgi import get_wsgi_application

from apps.iot.management.commands.run_esp32_server import Esp32Server
from apps.iot.management.commands.run_iot_tls import Command as TlsCommand
from apps.iot.transport import local_network


class Command(BaseCommand):
    help = "Écoute HTTP sur une interface du réseau privé explicitement autorisé."

    def add_arguments(self, parser):
        parser.add_argument("--host", required=True)
        parser.add_argument("--port", default=8000, type=int)
        parser.add_argument("--advertise", required=True)

    def handle(self, host, port, advertise, **options):
        try:
            address = IPv4Address(host)
        except ValueError as error:
            raise CommandError("Adresse IPv4 du réseau privé requise.") from error
        network = local_network()
        if (not settings.SMARTFARM_PROTECTED or not network or address not in network or
                address in (network.network_address, network.broadcast_address)):
            raise CommandError("L’interface doit appartenir au réseau privé autorisé.")
        if not 1 <= port <= 65535:
            raise CommandError("Port HTTP invalide.")
        settings.ALLOWED_HOSTS = [*settings.ALLOWED_HOSTS, host]
        with Esp32Server((host, port), WSGIRequestHandler) as server:
            server.set_app(StaticFilesHandler(get_wsgi_application()))
            announcement = TlsCommand().announce(host, port, advertise, secure=False)
            try:
                self.stdout.write(f"SmartFarm HTTP local sur {host}:{port}")
                self.stdout.flush()
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                announcement.close()

