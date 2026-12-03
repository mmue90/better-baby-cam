"""Offline-Werkzeug: neue Labor-CA und unabhängige Leaf-Identitäten."""
import argparse
import datetime as dt
import getpass
import ipaddress
import json
import os
import uuid
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from .security import client_uri, dns_name, pin


def write(path, data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    # Exklusive Erzeugung; vorhandene Dateien werden nie überschrieben.
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as file:
        file.write(data)


def write_json(path, value):
    write(path, json.dumps(value, indent=2) + "\n")


def name(common_name):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])


def issue(subject, key, issuer, signer, days, role=None, san=None):
    now = dt.datetime.now(dt.timezone.utc)
    ca = role is None
    builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
               .public_key(key.public_key()).serial_number(x509.random_serial_number())
               .not_valid_before(now - dt.timedelta(minutes=5))
               .not_valid_after(now + dt.timedelta(days=days))
               .add_extension(x509.BasicConstraints(ca=ca, path_length=0 if ca else None), critical=True)
               .add_extension(x509.KeyUsage(digital_signature=not ca, content_commitment=False,
                   key_encipherment=False, data_encipherment=False, key_agreement=False,
                   key_cert_sign=ca, crl_sign=ca, encipher_only=False, decipher_only=False), critical=True)
               .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
               .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), critical=False))
    if not ca:
        eku = ExtendedKeyUsageOID.SERVER_AUTH if role == "server" else ExtendedKeyUsageOID.CLIENT_AUTH
        builder = (builder.add_extension(x509.ExtendedKeyUsage([eku]), critical=True)
                   .add_extension(x509.SubjectAlternativeName([san]), critical=False))
    return builder.sign(signer, hashes.SHA256())


def generate(output, bind, port, servers, passwords, ca_password, mdns=True):
    """Passwörter bleiben im Arbeitsspeicher; Ausgabe nur in ein neues Verzeichnis."""
    output = Path(output).expanduser().resolve()
    address = ipaddress.ip_address(bind)
    if (address.version != 4 or address.is_unspecified or address.is_multicast or
            not (address.is_private or address.is_link_local) or (address.is_loopback and mdns)):
        raise ValueError("Explizite IPv4-Laboradresse erforderlich")
    if not 1 <= servers <= 4 or not 1 <= len(passwords) <= 16 or not 1024 <= port <= 65536 - servers:
        raise ValueError("Ungültige Anzahl oder Port")
    if any(len(p) < 12 for p in [ca_password, *passwords]):
        raise ValueError("Mindestens 12 Passwortzeichen/-bytes erforderlich")
    if any((parent / ".git").exists() for parent in (output, *output.parents)):
        raise ValueError("Labor-PKI außerhalb eines Git-Arbeitsverzeichnisses erzeugen")
    previous = os.umask(0o077)
    try:
        output.mkdir(mode=0o700, parents=False, exist_ok=False)
        offline = output / "offline-ca"
        offline.mkdir(mode=0o700)
        ca_key = ec.generate_private_key(ec.SECP256R1())
        ca_name = name("Better Baby Cam offline laboratory CA")
        ca = issue(ca_name, ca_key, ca_name, ca_key, 365)
        ca_pem = ca.public_bytes(serialization.Encoding.PEM)
        write(offline / "ca.pem", ca_pem)
        write(offline / "ca.key", ca_key.private_bytes(serialization.Encoding.PEM,
              serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(ca_password)))
        clients, client_dirs = [], []
        for index, password in enumerate(passwords, 1):
            folder = output / f"client-{index}"
            folder.mkdir(mode=0o700)
            identity = str(uuid.uuid4())
            key = ec.generate_private_key(ec.SECP256R1())
            cert = issue(name(identity), key, ca_name, ca_key, 90, "client",
                         x509.UniformResourceIdentifier(client_uri(identity)))
            p12 = pkcs12.serialize_key_and_certificates(
                b"babycam-lab-client", key, cert, [ca],
                serialization.BestAvailableEncryption(password))
            write(folder / "client.p12", p12)
            write(folder / "ca.pem", ca_pem)
            clients.append(dict(client_id=identity, spki_sha256=pin(cert)))
            client_dirs.append(folder)
        peers = []
        for index in range(1, servers + 1):
            folder = output / f"server-{index}"
            folder.mkdir(mode=0o700)
            identity = str(uuid.uuid4())
            key = ec.generate_private_key(ec.SECP256R1())
            cert = issue(name(identity), key, ca_name, ca_key, 90, "server",
                         x509.DNSName(dns_name(identity)))
            write(folder / "server.key", key.private_bytes(serialization.Encoding.PEM,
                  serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            write(folder / "server.pem", cert.public_bytes(serialization.Encoding.PEM))
            write(folder / "ca.pem", ca_pem)
            write_json(folder / "config.json", dict(bind_address=str(address), port=port+index-1,
                server_id=identity, server_cert="server.pem", server_key="server.key",
                ca_cert="ca.pem", allowed_clients=clients, mdns=mdns))
            peers.append(dict(server_id=identity, dns_name=dns_name(identity),
                              port=port+index-1, spki_sha256=pin(cert)))
        for folder, client in zip(client_dirs, clients):
            write_json(folder / "peers.json", dict(client_id=client["client_id"],
                client_spki_sha256=client["spki_sha256"], servers=peers,
                ca_sha256=ca.fingerprint(hashes.SHA256()).hex()))
    finally:
        os.umask(previous)


def password(prompt):
    first = getpass.getpass(prompt)
    if len(first) < 12 or getpass.getpass("Wiederholen: ") != first:
        raise ValueError("Passwort zu kurz oder nicht identisch")
    return first.encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--bind", required=True)
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--servers", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--clients", type=int, choices=range(1, 17), default=1)
    parser.add_argument("--no-mdns", action="store_true")
    args = parser.parse_args()
    ca_password = password("Passwort für Offline-CA: ")
    passwords = [password(f"PKCS12-Passwort Client {i+1}: ") for i in range(args.clients)]
    generate(args.out, args.bind, args.port, args.servers, passwords, ca_password, not args.no_mdns)
    print("Labor-PKI lokal erzeugt. Offline-CA separat sichern; nur jeweiliges Serververzeichnis mounten.")


if __name__ == "__main__":
    main()
