# TURN – coturn 4.19.2

Stand 03.12.2026. Aktualisierung des Laborcontainers, keine Produktivfreigabe.

- Upstream [Release 4.19.2](https://github.com/coturn/coturn/releases/tag/4.19.2), veröffentlicht am 18.11.2026; Commit `32d62f3be6180bd9e870e5d5bb4c047075b4627c`. Das Dockerfile prüft den Commit nach Fetch des Tags und die tatsächliche Binary-Version nach dem Build. Der Tag ist nicht signiert; die feste Revision ist eine Integritätsbindung, kein unabhängiger Signaturnachweis.
- Das Debian-Trixie-Paket 4.6.1-2 wird nicht mehr installiert. [Debian Security Tracker](https://security-tracker.debian.org/tracker/source-package/coturn), [Upstream Security Advisories](https://github.com/coturn/coturn/security/advisories), [Fedora-Sicherheitsupdate 4.19.2](https://bodhi.fedoraproject.org/updates/FEDORA-2026-54b7103fe1).
- Mehrstufiger Build auf Debian Trixie Slim, CFLAGS=-O2; nur turnserver, STUN-Testutility und Lizenz werden aus dem Build-Stage übernommen. SQLite, OpenSSL, libevent bleiben; PostgreSQL, MySQL, MongoDB, Redis, Prometheus, systemd und SCTP-Support im TURN-Server deaktiviert. WebRTC-DataChannels (SCTP über DTLS als Endgeräte-Nutzdaten) bleiben davon unberührt.
- CLI und DTLS-Listener sind seit 4.18 standardmäßig aus; explizit cli=0, dtls=0, web-admin=0. TLS 1.0/1.1 bleiben standardmäßig deaktiviert. TCP/TLS zum TURN-Server bleiben aktiv, TCP-Relay zum Peer bleibt aus.
- IPv6-Adressvergleich ist upstream lexikografisch korrigiert; Nichtnull-Bereich ::1 bis zur maximalen IPv6-Adresse ersetzt die 16 historischen Bereiche. :: bleibt durch coturn selbst gesperrt. IPv4-Sperren bleiben unverändert. Kein IPv6-Relay.
- Updates: Version, Commit, Build-Versionsprüfung, CI-Versionsprüfung, ggf. Laufzeitabhängigkeiten und diese Dokumentation gemeinsam anpassen; vollständige Regression ausführen. Kein automatischer Wechsel auf latest. Debian-Basis und übrige Pakete sind noch nicht vollständig gepinnt; CVE-/SBOM-Prüfung weiterhin erforderlich. Die Versionsbindung verhindert unbeabsichtigte Updates, erfordert aber aktive Pflege.

Konfiguration aus runtime/config.json und turn.secret beim Start in /tmp; kein externer Datenbankdienst. UDP-Relay, TURN über UDP/TCP und TURN-TLS über TCP. [Betriebsanleitung](../README.md), [Tests](../tests/README.md).
