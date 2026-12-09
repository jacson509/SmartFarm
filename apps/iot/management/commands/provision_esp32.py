import secrets

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.actuators.models import Actuator
from apps.facilities.models import Space
from apps.iot.models import Device
from apps.iot.services import key_digest


class Command(BaseCommand):
    help = "Associe un nouvel ESP32 à un espace et génère sa clé, ou renouvelle la clé avec --rotate."

    def add_arguments(self, parser):
        parser.add_argument("identifier")
        parser.add_argument("--space", type=int)
        parser.add_argument("--actuator", type=int)
        parser.add_argument("--rotate", action="store_true")

    @transaction.atomic
    def handle(self, identifier, space, actuator, rotate, **options):
        key = secrets.token_urlsafe(32)
        digest = key_digest(key)
        if rotate:
            if space is not None or actuator is not None:
                raise CommandError("Utilisez --rotate sans modifier les associations.")
            if not Device.objects.filter(identifier=identifier, enabled=True, key_expires_at__isnull=True).update(key_digest=digest):
                raise CommandError("Appareil introuvable.")
        else:
            location = Space.objects.filter(pk=space, is_active=True, building__is_active=True).first()
            if not location:
                raise CommandError("Indiquez l’identifiant d’un espace actif avec --space.")
            relay = None
            if actuator is not None:
                relay = Actuator.objects.filter(pk=actuator, space=location, is_active=True).first()
                if not relay:
                    raise CommandError("Indiquez un actionneur actif du même espace.")
            device = Device(identifier=identifier, space=location, actuator=relay, key_digest=digest)
            try:
                device.full_clean()
            except ValidationError as error:
                raise CommandError("; ".join(error.messages)) from error
            device.save()
        self.stdout.write(f"Identifiant ESP32 : {identifier}")
        self.stdout.write(f"Clé à copier dans local_config.h : {key}")

