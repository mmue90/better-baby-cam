"""Labor-PKI: TLS und explizite Zertifikats-/Peerprüfung."""
import hashlib
import hmac
import ipaddress
import json
import ssl
import stat
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID

from .protocol import hex64, integer, uuid4, unique_pairs


def pin(cert):
    return hashlib.sha256(cert.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )).hexdigest()


def dns_name(server_id):
    return f"lab-{server_id}.babycam.test"


def client_uri(client_id):
    return f"urn:babycam:lab:parent:{client_id}"


def leaf_identity(cert, role, identity):
    """PKIX-Zeit-/Kettenprüfung erfolgt durch OpenSSL im TLS-Handshake."""
    key = cert.public_key()
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        raise ValueError("invalid_certificate")
    if cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
        raise ValueError("invalid_certificate")
    usage = cert.extensions.get_extension_for_class(x509.KeyUsage).value
    if not usage.digital_signature or usage.key_cert_sign or usage.crl_sign:
        raise ValueError("invalid_certificate")
    eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    expected = ExtendedKeyUsageOID.SERVER_AUTH if role == "server" else ExtendedKeyUsageOID.CLIENT_AUTH
    if list(eku) != [expected]:
        raise ValueError("invalid_certificate")
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    name = x509.DNSName(dns_name(identity)) if role == "server" else x509.UniformResourceIdentifier(client_uri(identity))
    if list(san) != [name]:
        raise ValueError("invalid_certificate")


def authorize(der, allowed):
    if not der:
        raise ValueError("unauthorized")
    cert = x509.load_der_x509_certificate(der)
    actual = pin(cert)
    for client_id, expected in allowed.items():
        if hmac.compare_digest(actual, expected):
            leaf_identity(cert, "client", client_id)
            return client_id, actual
    raise ValueError("unauthorized")


def parse_allowlist(entries):
    if type(entries) is not list:
        raise ValueError("invalid_allowlist")
    result = {}
    for entry in entries:
        if (type(entry) is not dict or set(entry) != {"client_id", "spki_sha256"}
                or not uuid4(entry["client_id"]) or not hex64(entry["spki_sha256"])
                or entry["client_id"] in result or entry["spki_sha256"] in result.values()):
            raise ValueError("invalid_allowlist")
        result[entry["client_id"]] = entry["spki_sha256"]
    return result


def read_config(path):
    path = Path(path).resolve()
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)
    mandatory = {"bind_address", "port", "server_id", "server_cert", "server_key",
                 "ca_cert", "allowed_clients"}
    if type(data) is not dict or not mandatory <= set(data) or set(data) - mandatory - {"mdns"}:
        raise ValueError("invalid_config")
    address = ipaddress.ip_address(data["bind_address"])
    mdns = data.get("mdns", True)
    if (address.version != 4 or address.is_unspecified or address.is_multicast or
            not (address.is_private or address.is_link_local) or
            (address.is_loopback and mdns) or type(mdns) is not bool):
        raise ValueError("explicit_ipv4_lab_address_required")
    if not integer(data["port"], 1024, 65535) or not uuid4(data["server_id"]):
        raise ValueError("invalid_config")
    data["bind_address"] = str(address)
    data["mdns"] = mdns
    data["allowed_clients"] = parse_allowlist(data["allowed_clients"])
    for name in ("server_cert", "server_key", "ca_cert"):
        if type(data[name]) is not str:
            raise ValueError("invalid_config")
        data[name] = path.parent / data[name]
    return data


def tls_context(config):
    key = config["server_key"]
    if not key.is_file() or stat.S_IMODE(key.stat().st_mode) & 0o077:
        raise ValueError("private_key_permissions")
    cert = x509.load_pem_x509_certificate(config["server_cert"].read_bytes())
    leaf_identity(cert, "server", config["server_id"])
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.verify_mode = ssl.CERT_REQUIRED
    context.num_tickets = 0
    context.options |= ssl.OP_NO_COMPRESSION | ssl.OP_NO_TICKET
    context.load_verify_locations(cafile=str(config["ca_cert"]))
    context.load_cert_chain(str(config["server_cert"]), str(key))
    return context
