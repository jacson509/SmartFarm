"""Créer sur un poste de confiance le QR Wi-Fi de l'étiquette SmartFarm."""

import argparse
from getpass import getpass
from hashlib import file_digest
from pathlib import Path
import re
import sys


WHEEL = Path(__file__).resolve().parent / "wheels" / "segno-1.6.6-py3-none-any.whl"
WHEEL_SHA256 = "28c7d081ed0cf935e0411293a465efd4d500704072cdb039778a2ab8736190c7"


def write_label(identifier, password, destination):
    if not re.fullmatch(r"sf-[0-9a-f]{12}", identifier):
        raise ValueError("Utilise l’identifiant indiqué sur la carte, au format sf- suivi de 12 caractères.")
    if not re.fullmatch(r"[0-9a-f]{20}", password):
        raise ValueError("La clé d’installation doit contenir 20 caractères hexadécimaux.")
    with WHEEL.open("rb") as wheel:
        if file_digest(wheel, "sha256").hexdigest() != WHEEL_SHA256:
            raise ValueError("Le fichier Segno fourni ne correspond pas à son empreinte.")
    sys.path.insert(0, str(WHEEL))
    try:
        from segno.helpers import make_wifi

        ssid = "SmartFarm-Setup-" + identifier[3:]
        qr = make_wifi(ssid=ssid, password=password, security="WPA")
        with destination.open("xb") as label:
            qr.save(label, kind="svg", scale=8, light="#ffffff", dark="#000000", title=ssid)
    finally:
        sys.path.remove(str(WHEEL))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identifier", help="Identifiant affiché par l’ESP32, au format sf-…")
    parser.add_argument("destination", type=Path, help="Nouveau fichier SVG dans un dossier privé")
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("Lance la commande dans un terminal interactif pour saisir la clé sans l’afficher.")
    try:
        write_label(args.identifier, getpass("Clé d’installation ESP32 : "), args.destination)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Étiquette créée : {args.destination}")


if __name__ == "__main__":
    main()

