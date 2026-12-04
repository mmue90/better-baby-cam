"""Lokale Vorprüfung für den WSL-Launcher, ohne Zertifikate zu verändern."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import uuid


def lan_address(value):
    address = ipaddress.IPv4Address(value)
    if not any(address in ipaddress.IPv4Network(network) for network in
               ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")):
        raise ValueError("Eine private IPv4-LAN-Adresse ist erforderlich.")
    return str(address)


def interface_addresses():
    interfaces = json.loads(subprocess.check_output(
        ["ip", "-j", "-4", "address", "show", "up"], text=True))
    return {entry["local"] for interface in interfaces
            if "MULTICAST" in interface.get("flags", [])
            and not interface.get("ifname", "").startswith(("lo", "docker", "br-", "veth"))
            for entry in interface.get("addr_info", [])
            if entry.get("family") == "inet" and entry.get("scope") != "host"}


def validate_root(root, create=False):
    root = Path(root).expanduser().resolve()
    if root in (Path("/"), Path("/mnt")) or Path("/mnt") in root.parents:
        raise ValueError("Labor-PKI im Linux-Dateisystem ablegen, nicht unter /mnt.")
    if any((p / ".git").exists() for p in (root, *root.parents)):
        raise ValueError("Labor-PKI außerhalb des Git-Arbeitsverzeichnisses ablegen.")
    if create:
        if root.exists():
            raise ValueError("Initialisierung verweigert: Ziel existiert bereits.")
        if not root.parent.is_dir():
            raise ValueError("Übergeordnetes PKI-Verzeichnis fehlt.")
    elif not root.is_dir():
        raise ValueError("Labor-PKI fehlt. Einmalig mit --initialize erzeugen.")
    return root


def validate_servers(root, count, addresses, expected=None):
    seen_ids, seen_ports = set(), set()
    selected_address = lan_address(expected) if expected else None
    for i in range(1, count + 1):
        folder = root / f"server-{i}"
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError(f"server-{i}: Verzeichnis fehlt oder ist ein Symlink.")
        required = {"server.key", "server.pem", "ca.pem", "config.json"}
        if {p.name for p in folder.iterdir()} != required:
            raise ValueError(f"server-{i}: Nur die vier vorgesehenen Serverdateien mounten.")
        for path in folder.iterdir():
            if path.is_symlink() or not path.is_file() or not os.access(path, os.R_OK):
                raise ValueError(f"server-{i}: Ungültige oder nicht lesbare Serverdatei.")
        if stat.S_IMODE((folder / "server.key").stat().st_mode) & 0o077:
            raise ValueError(f"server-{i}: Privater Schlüssel muss auf 0600/0400 beschränkt sein.")
        config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        if any(config.get(key) != value for key, value in
               (("server_cert", "server.pem"), ("server_key", "server.key"), ("ca_cert", "ca.pem"))):
            raise ValueError(f"server-{i}: Zertifikatspfade müssen relativ und unverändert sein.")
        address = lan_address(config["bind_address"])
        if selected_address is None:
            selected_address = address
        if address != selected_address or address not in addresses:
            raise ValueError(f"server-{i}: LAN-IP stimmt nicht mit der aktuellen WSL-Schnittstelle überein.")
        if config.get("mdns", True) is not True:
            raise ValueError(f"server-{i}: mDNS muss für diese Testumgebung aktiviert sein.")
        identity = config["server_id"]
        parsed = uuid.UUID(identity)
        port = config["port"]
        if (parsed.version != 4 or str(parsed) != identity or identity in seen_ids
                or type(port) is not int or not 1024 <= port <= 65535 or port in seen_ports):
            raise ValueError(f"server-{i}: Ungültige oder doppelte ID/Port.")
        seen_ids.add(identity)
        seen_ports.add(port)
        print(f"Simulator {i}: {address}:{port} (mDNS aktiviert)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("initialize", "start"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--servers", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--lan-address")
    args = parser.parse_args()
    try:
        root = validate_root(args.root, create=args.phase == "initialize")
        addresses = interface_addresses()
        if args.phase == "initialize":
            if not args.lan_address or lan_address(args.lan_address) not in addresses:
                raise ValueError("Für die Initialisierung die tatsächliche Windows-LAN-IP angeben; sie muss in WSL sichtbar sein.")
        else:
            validate_servers(root, args.servers, addresses, args.lan_address)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError) as error:
        # Keine Konfigurationsinhalte, Schlüssel oder Passwörter ausgeben.
        if isinstance(error, (json.JSONDecodeError, KeyError, TypeError, AttributeError)):
            print("Vorprüfung: Ungültige Konfiguration.", file=sys.stderr)
        else:
            print("Vorprüfung fehlgeschlagen: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
