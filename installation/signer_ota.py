"""Signer une application SmartFarm ESP32 avec la clé de distribution privée."""

import argparse
import hashlib
import re
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("version")
    parser.add_argument("build", type=int)
    parser.add_argument("private_key", type=Path)
    parser.add_argument("--openssl", default="openssl")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9._+~-]{1,32}", args.version) or not 0 < args.build <= 2147483647:
        parser.error("Version ou compilation invalide.")
    if (args.image.suffix.lower() != ".bin" or not 256 <= args.image.stat().st_size <= 0x140000):
        parser.error("Cette application dépasse la taille du slot OTA ou ne correspond pas à un .bin.")
    image = args.image.read_bytes()
    if image[0] != 0xe9 or image[12:14] != b"\0\0" or image[32:36] != b"\x32\x54\xcd\xab":
        parser.error("Le fichier doit contenir l’application ESP32.")
    manifest = (f"smartfarm-release-v1\nesp32-sen66-v1\n{args.version}\n{args.build}\n"
                f"{len(image)}\n{hashlib.sha256(image).hexdigest()}\n").encode("ascii")
    result = subprocess.run([args.openssl, "dgst", "-sha256", "-sign", str(args.private_key)],
                            input=manifest, stdout=subprocess.PIPE, check=True, timeout=15)
    if not 60 <= len(result.stdout) <= 80:
        parser.error("La clé de distribution attendue est une clé ECDSA P-256.")
    signature = args.image.with_suffix(".sig")
    with signature.open("xb") as stream:
        stream.write(result.stdout)
    print(signature)


if __name__ == "__main__":
    main()

