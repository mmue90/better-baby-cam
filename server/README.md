# Externer Relay – erster Implementierungsentwurf

Stand 03.12.2026. Nur Laborbetrieb mit künstlichen Daten. R03/R04/R06/R08/R18, O05/O06/O11/O12. Kein Einsatz am Kind und keine öffentliche Freigabe. Simulator und Lab-v1 bleiben unverändert.

## Architektur

Ein Debian-Trixie-Slim-Image enthält einen asyncio/aiohttp-WSS-Dienst und coturn 4.19.2 aus einem festgelegten Upstream-Commit (kein Debian-coturn-Paket). Python startet und überwacht coturn; Docker init sammelt Kindprozesse ein. Fällt coturn aus, endet der Container mit Fehler und die Restart-Policy startet ihn neu. Keine Transcodierung, kein Datenbankserver, keine Medienaufzeichnung. Coturn kann eine temporäre SQLite-Datei in /tmp anlegen. Rendezvous-Zustand ist flüchtig, keine Offline-Queue. Maximal 64 Geräte, ein Socket je ID. Keine automatische Kopplung, keine produktive Identität, keine Signaturprüfung am Relay. Endgeräte müssen vor WebRTC die gegenseitige signierte Identität einschließlich SDP/DTLS-Fingerprint, ICE und Replay-Schutz prüfen (O05). Signaling-Inhalte können für den Server sichtbar sein. Relay-Anmeldung ist kein Nachweis gesunder Sensoren oder einer funktionierenden E2E-Verbindung.

## Provisionierung auf Linux (zunächst abgeschottetes Testnetz)

Docker Compose v2, IPv4, DNS-Name, gültiges TLS-Zertifikat mit vollständiger Kette für diesen Namen, synchronisierte Uhr. Host-Netzwerk vermeidet zusätzliche Docker-NAT-Schicht bei TURN; dedizierte VM empfohlen. Nur die vorgesehene Host-IP binden. Bei NAT bind_ip=lokale IP und public_ip=öffentliche IP; Portweiterleitung muss portgleich sein, außer WSS 443 → 8443. Kein CGNAT ohne öffentliche Erreichbarkeit. IPv6-Relay nicht unterstützt. Hairpin-/Relay-zu-Relay-Erreichbarkeit separat testen.

1. Im Verzeichnis server/:
   ```bash
   umask 077
   mkdir -p runtime
   cp config.example.json runtime/config.json
   openssl rand -hex 32 > runtime/turn.secret
   ```
2. TLS-Kette als runtime/tls.crt und privaten Schlüssel als runtime/tls.key bereitstellen. Für jedes Gerät separat einen zufälligen Token erzeugen:
   ```bash
   token=$(openssl rand -hex 32)
   printf '%s' "$token" | sha256sum
   # Token sicher und getrennt an das Gerät übergeben, nur Hash in JSON.
   unset token
   ```
   Beispielstruktur (Platzhalter durch echte 64-stellige Hex-Hashes ersetzen):
   ```json
   {
     "bind_ip": "192.0.2.10",
     "public_ip": "203.0.113.10",
     "hostname": "relay.example.invalid",
     "devices": {
       "child": {"token_sha256": "HASH_CHILD", "peers": ["parent"]},
       "parent": {"token_sha256": "HASH_PARENT", "peers": ["child"]}
     }
   }
   ```
   IPs und Hostname sind Platzhalter. Bei direkt öffentlicher IP beide IPs gleich setzen. Peer-Listen müssen gegenseitig sein; zusätzliche Kameras analog. Kein Default-Token; leere Liste führt zu Startfehler. Tokens sind nur Relay-Zugang, keine Peer-Vertrauensanker. Widerruf durch Entfernen der Geräte samt Peer-Einträgen und Neustart; bereits ausgegebene TURN-Credentials können bis zum Ablauf nutzbar sein. Notfall: TURN-Secret rotieren und neu starten. Zertifikatswechsel erfordert Neustart.
3. Rechte bei Docker ohne User-Namespace:
   ```bash
   sudo chown -R root:10001 runtime
   sudo chmod 750 runtime
   sudo chmod 640 runtime/config.json runtime/turn.secret runtime/tls.crt runtime/tls.key
   ```
4. Lokal bauen:
   ```bash
   docker build -t babycam-relay:dev .
   ```
   Lokal statt Registry das Image im Compose-Override auf babycam-relay:dev setzen, dann docker compose up -d --pull never. Nach manueller GHCR-Veröffentlichung:
   ```bash
   docker login ghcr.io -u DEIN_GITHUB_LOGIN
   docker compose pull
   docker compose up -d
   docker compose ps
   docker compose logs --tail 30
   ```
   Private Registry: PAT classic mit read:packages und Paket-Lesezugriff nötig. RELAY_TAG=sha-<vollständiger Commit-SHA> für versionsbezogene Ausrollung, Digest für Unveränderlichkeit. edge ist beweglich. Updates bewusst per pull/up, kein automatisches Deployment.

## Ports und Firewall

| Port | Transport | Funktion |
|---|---|---|
| 8443 | TCP/TLS | WSS, /healthz |
| 443 | TCP/TLS | optional externe Weiterleitung auf 8443 |
| 3478 | UDP/TCP | STUN/TURN |
| 5349 | TCP/TLS | TURN-TLS |
| 49160–49259 | UDP | TURN-Relay-Allokationen |

Keine Docker-Socket-Mounts. Host-Firewall muss zusätzlich TURN-Ausgang zu privaten, Loopback-, Link-local-, Metadaten-, Management- und anderen geschützten Netzen verhindern (auch öffentlich adressierte interne Dienste); bei eigener öffentlicher IP nur notwendigen Relay-Portbereich als Peer-Ziel erlauben. Coturn-IP-Sperren allein ersetzen diese Regeln nicht. Authentifizierte TURN-Nutzer können erlaubte öffentliche Ziele erreichen; kein Open Relay ohne Credentials. Vorgelagerte Verbindungs-/Paketlimits gegen DoS einrichten; vor Internetfreigabe negativ testen. WSS und TURN-TLS sind separate Protokolle; 443-only-Netze brauchen separaten TURN-TLS-Port/Host auf 443, hier nicht umgesetzt. HTTP-Reverse-Proxy allein transportiert kein TURN.

## Vorgeschlagener Relay-Wire-Adapter v1

Separat von babycam.lab.v1 und Produkt-Peer-Protokoll; noch kein verbindlicher Clientvertrag. WSS /relay/v1, Headers X-Device-ID und Authorization: Bearer <Token>. Kein Browser-Origin; native Geräte vorgesehen. TLS-Zertifikat regulär validieren. JSON-Textframes, version=1 (Integer), max. 64 KiB, payload UTF-8-String max. 32 KiB. 10 Nachrichten/s, Burst 30 je Verbindung; Ping/Pong bei Leerlauf. 2 s Sendefrist, keine Offline-Queue. Keine Zustellbestätigung, Endgeräte verwalten Reconnect und Signaling-Zustand.

- Server → Client: {"version":1,"type":"ready"} bedeutet nur Relay-Anmeldung.
- Client → Server: {"version":1,"type":"signal","to":"parent","payload":"<signierter Peer-Umschlag>"}
- Server → Ziel: {"version":1,"type":"signal","from":"child","payload":"<unverändert>"}
- Client → Server: {"version":1,"type":"turn_credentials"}
- Server → Client: {"version":1,"type":"turn_credentials","urls":[...],"username":"<unix-ablauf>:child","credential":"<base64>","expires_at":123}
- Fehler: {"version":1,"type":"error","code":"forbidden|peer_unavailable|rate_limited"}; unzulässige Frames schließen Verbindung. 401 falsche Anmeldung, 409 ID bereits online.

TURN-REST-Credentials (HMAC-SHA1 nach coturn), 3600 s gültig; höchstens einmal je 30 s pro Socket. Client muss Ablauf, Erneuerung und ICE-Restart behandeln; Allocation-Laufzeit begrenzt auf 600 s (Refresh erforderlich). Quoten 4 pro Nutzer/32 insgesamt, 1 MB/s je Session und 8 MB/s Gesamtkapazität als Startwerte. Nur expliziter AUTO-Modus verwendet Relay; LOCAL_ONLY/DIRECT dürfen keine externen Kontakte herstellen.

## CI, Ressourcen und Tests

Relay CI baut AMD64, führt Unit-/WSS-Routingtests und Docker-Smoke aus. Relay GHCR testet das native AMD64-Image und veröffentlicht nur bei manuellem Aufruf auf main mit publish=true; siehe RELEASE.md. Kein automatischer Merge, kein Release oder Host-Rollout. Paket privat belassen, Zugriff prüfen. Coturn-Quellcommit und Version festgelegt; Basis und übrige Debian-Pakete noch nicht digest-/versionsgepinnt, Actions im Relay-GHCR-Workflow sind SHA-gepinnt; übrige Lieferkette vor Freigabe prüfen. Abhängigkeits-/CVE-Prüfung, echtes TURN Allocate/Refresh/Permission/ChannelData, blockierte private Ziele, Client Isolation, Relay-zu-Relay, TLS-Interop, Ende-zu-Ende-Peer-Authentifizierung, Ausfall-/Wiederverbindung, repräsentative Betriebs- und Lasttests offen.

Compose-Startlimits: 1 CPU, 256 MiB, 64 PIDs; nicht gemessen. Keine garantierte Kapazität. Bei 3 Mbit/s Video + Audio etwa 3 Mbit/s eingehend und 3 Mbit/s ausgehend pro aktivem weitergeleitetem Stream, zuzüglich Protokolloverhead. Server-Health prüft HTTPS und coturn-Prozessstatus, nicht Ende-zu-Ende-TURN. Docker-Neustart bei Prozessende; unhealthy allein löst keinen Neustart aus. Keine Logs von Payloads oder Geheimnissen; coturn-Detail-Logs absichtlich deaktiviert, kontrollierte Diagnose im Labor separat planen. Kein Betrieb mit echten Kinderdaten bis zur dokumentierten Freigabe.

Referenzen: https://manpages.debian.org/trixie/coturn/turnserver.1.en.html und https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images.

### TURN-Protokollintegration

[Reproduzierbare Tests](tests/README.md) mit echtem coturn in isoliertem Docker-Netz: Allocate, Permissions, bidirektionale Send/Data Indications und ChannelData, Refresh/Release, Credential-Negativtests, Benutzerquote, Relay-zu-Relay und TLS-Hostname. CI und GHCR-Workflow enthalten diese zusätzliche Prüfstufe; Ergebnis siehe Actions. Keine Änderung des Produkt-Images und keine Abnahme.

### Coturn aktualisieren

[Build- und Versionshinweise](turn/README.md). Der Quellbuild ist mehrstufig; keine Compiler oder Git im Laufzeitimage. SQLite bleibt als lokale Option, externe Datenbanktreiber und Prometheus entfallen. Unveränderte Ports, REST-Credentials, Quoten und Client-Schnittstellen. CI prüft die tatsächliche Binary-Version, TURN-Datenpfade und IP-Sperren. Sicherheitsprüfung aller übrigen Abhängigkeiten und Ressourcenmessung auf Zielhardware bleiben offen. ARM64 ist keine Zielarchitektur des Relay-Servers.

### Ressourcenbenchmark

[Benchmark-Suite](benchmarks/README.md) für GitHub Actions und lokale Linux-Docker-Hosts (cgroup v2). Synthetische Full-HD-Nutzdaten, UDP/TCP/TLS, einfache und doppelte Relay-Pfade, RAM/CPU/Netz/Verlust/RTT, CSV/JSON/Markdown/SVG. Keine Änderung am Runtime-Image, keine Produktabnahme.

### GHCR-Veröffentlichung

Siehe [Veröffentlichungsanleitung](RELEASE.md). Nativer AMD64-Build mit vollständigen Tests und separater Artefaktprüfung; das exakt getestete Image wird ohne erneuten Build veröffentlicht. Nur manuell auf main mit publish=true; Standard ist ein Testlauf ohne Registry-Schreibzugriff. Kein automatischer Rollout.

## Lizenz

Eigener Server-Code AGPL-3.0-or-later, siehe [LICENSE](LICENSE) und [Fremdhinweise](THIRD_PARTY_NOTICES.md). coturn bleibt BSD-3-Clause, Debian- und Python-Pakete behalten ihre Lizenzen. Vor externer Weitergabe vollständigen korrespondierenden Quellcode anbieten; bei modifiziertem Netzwerkbetrieb das deutlich sichtbare Quellcodeangebot gemäß AGPL § 13 sicherstellen. Der private Repo-Link allein genügt nicht. Umsetzung des Angebots und vollständige Image-Prüfung offen; siehe [Lizenzkonzept](../docs/LICENSING.md).
