import ipaddress
import re
import ssl

from django.conf import settings
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.management.base import BaseCommand, CommandError
from django.core.servers.basehttp import WSGIRequestHandler
from django.core.wsgi import get_wsgi_application

from apps.iot.management.commands.run_esp32_server import Esp32Server


class Command(BaseCommand):
    help = "Lance le serveur HTTPS local de démonstration avec un certificat fourni."

    def add_arguments(self, parser):
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument("--port", default=8443, type=int)
        parser.add_argument("--cert", required=True)
        parser.add_argument("--key", required=True)
        parser.add_argument("--advertise", metavar="HOSTNAME", help="Nom .local à annoncer si zeroconf est installé.")

    def handle(self, host, port, cert, key, advertise, **options):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert, key)

        def secure_application(environ, start_response):
            environ["wsgi.url_scheme"] = "https"
            return application(environ, start_response)

        application = StaticFilesHandler(get_wsgi_application())
        settings.ALLOWED_HOSTS = list(set([*settings.ALLOWED_HOSTS, host]))
        announcement = self.announce(host, port, advertise) if advertise else None
        try:
            self.serve(host, port, context, secure_application)
        finally:
            if announcement:
                announcement.close()

    def serve(self, host, port, context, application):
        with Esp32Server((host, port), WSGIRequestHandler) as server:
            server.set_app(application)
            server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
            self.stdout.write(f"Démonstration SmartFarm HTTPS sur {host}:{port}")
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass

    def announce(self, host, port, advertise, *, secure=True):
        try:
            address = ipaddress.IPv4Address(host)
        except ValueError:
            raise CommandError("--host doit être l’adresse IPv4 locale avec --advertise.") from None
        if address.is_unspecified or address.is_loopback or address.is_multicast:
            raise CommandError("--host doit être l’adresse IPv4 du réseau local.")
        if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.local", advertise):
            raise CommandError("Indiquez un nom simple comme smartfarm.local.")
        try:
            from zeroconf import IPVersion, ServiceInfo, Zeroconf
        except ImportError:
            raise CommandError("Installez requirements-discovery.txt pour activer mDNS.") from None
        settings.ALLOWED_HOSTS.append(advertise)
        kind = "_smartfarm._tcp.local." if secure else "_sf-local._tcp.local."
        info = ServiceInfo(kind, f"{advertise.split('.')[0]}.{kind}", port=port,
                           addresses=[address.packed], server=advertise + ".", properties={"tls": "1" if secure else "0"})
        discovery = Zeroconf(interfaces=[host], ip_version=IPVersion.V4Only)
        try:
            discovery.register_service(info)
        except Exception:
            discovery.close()
            raise
        return discovery
