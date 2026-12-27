"""Labor-PKCS12 verlustfrei neu verpacken (Linux, OpenSSL 3, keine Klartextdatei)."""

import argparse
import getpass
import hashlib
import json
import os
import sys
from pathlib import Path

from a3b_support.lab.pki import android_bundle
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import ExtendedKeyUsageOID

MAX_IMPORT = 65536


def require(condition):
    if not condition:
        raise ValueError("Laboridentität stimmt nicht")


def public_bytes(key):
    return key.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def read_bounded(path):
    with path.open("rb") as stream:
        data = stream.read(MAX_IMPORT + 1)
    require(0 < len(data) <= MAX_IMPORT)
    return data


def repackage(source, password, destination):
    """Prüft unveränderte Identität; schreibt nur neuen verschlüsselten Container."""
    require(isinstance(password, bytes) and 0 < len(password) <= 256)
    require(not any(c in password for c in (b"\x00", b"\r", b"\n")))
    source = Path(source)
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Zieldatei existiert")
    key, leaf, chain = pkcs12.load_key_and_certificates(
        read_bounded(source / "client.p12"), password
    )
    ca = x509.load_pem_x509_certificate(read_bounded(source / "ca.pem"))
    manifest = json.loads(read_bounded(source / "peers.json"))
    require(isinstance(key, ec.EllipticCurvePrivateKey) and isinstance(key.curve, ec.SECP256R1))
    require(leaf is not None and chain == [ca])
    require(public_bytes(key.public_key()) == public_bytes(leaf.public_key()))
    require(ca.fingerprint(hashes.SHA256()).hex() == manifest["ca_sha256"])
    require(
        hashlib.sha256(public_bytes(leaf.public_key())).hexdigest()
        == manifest["client_spki_sha256"]
    )
    require(
        leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        == x509.SubjectAlternativeName(
            [x509.UniformResourceIdentifier("urn:babycam:lab:parent:" + manifest["client_id"])]
        )
    )
    require(
        list(leaf.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value)
        == [ExtendedKeyUsageOID.CLIENT_AUTH]
    )
    leaf.verify_directly_issued_by(ca)
    data = android_bundle(key, leaf, ca, password)
    # Exklusive Erzeugung, vorhandene Identität nie überschreiben.
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client_directory", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        password = getpass.getpass("Bisheriges PKCS12-Passwort: ").encode("utf-8")
        repackage(args.client_directory, password, args.out)
    except Exception as exc:
        # Keine fremden Fehlertexte (könnten Pfade oder sensible Daten enthalten).
        print("Neu-Verpackung fehlgeschlagen: " + type(exc).__name__, file=sys.stderr)
        return 1
    print("PKCS12 neu verpackt; Schlüssel, Client-Zertifikat und CA unverändert.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
