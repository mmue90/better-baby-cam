# Relay-Benchmark – GitHub Actions und eigener Linux-Server

Stand 03.12.2026. Teilnachweis R04/R17, O06/O12; keine Produktabnahme.
Die Suite verändert weder Produktcode noch Dockerfile. Sie startet ausschließlich temporäre
Container aus dem angegebenen Relay-Image, niemals den bestehenden Produktivcontainer.
Keine öffentlichen Ports, keine externen Testziele, keine echten Aufnahmen.

## Lokale Ausführung

Voraussetzungen: Linux mit lokalem Docker Engine (cgroup v2), Docker-Zugriff,
lesbare Host-cgroup-Dateien, Python 3 (Standardbibliothek auf Host), OpenSSL, Git.
Docker Desktop, Remote-Docker, cgroup v1 und User-Namespace/Rootless-Sonderkonfigurationen
sind nicht validiert. Ein ggf. bereits belegtes Subnetz 192.0.2.0/24 führt zum Abbruch,
ohne fremde Docker-Netze zu ändern. Keine sudo-Installation oder Firewalländerung durch die Suite.

Im Repository-Stamm, nachdem der Benchmark-Branch verfügbar ist:

```bash
bash server/benchmarks/run.sh --seconds 30 --output benchmark-results
```

Alternativ ein bereits lokal geladenes Image aus GHCR testen (vorher ggf. docker login ghcr.io
und docker pull; Veröffentlichung ist separat):

```bash
RELAY_BENCH_IMAGE=ghcr.io/mmue90/better-baby-cam-relay:edge \
  bash server/benchmarks/run.sh --seconds 30 --output benchmark-results
```

Für reproduzierbare Vergleiche einen Digest oder sha-Tag verwenden. Das Skript löst das Image
einmal auf dessen lokale ID auf und misst genau dieses Image. Ohne RELAY_BENCH_IMAGE baut es
das aktuelle Repository. Kein automatischer Pull oder Deployment. Vorhandene Ergebnisdateien im
Ausgabeverzeichnis werden überschrieben. Andere Dienste bleiben unverändert, können aber durch
die Last beeinflusst werden; daher möglichst auf einem freien Testhost ausführen.

Beispiele:

```bash
# Kurzer Einzeltest
bash server/benchmarks/run.sh --modes udp --routes dual --streams 1 4 --seconds 10
# Vergleich mit zwei CPUs und anderem Speicherlimit
bash server/benchmarks/run.sh --cpus 2 --memory 512m --seconds 30 --output benchmark-results/2cpu
```

Standard: 1 CPU, 256 MiB, 64 Tasks, schreibgeschütztes Root-FS, keine Capabilities;
UDP/TCP/TLS; je Transport zwei Leerlaufprofile und 1/2/4/8 Streams für beide Routen.
Messfenster 3–120 s (keine langfristige Allocation-/Permission-Erneuerung). GitHub Actions
verwendet 8 s pro Profil als kurzer erster Vergleich; für Zielhardware 30–120 s und mehrere
Wiederholungen empfehlen. Workflow Relay Benchmark ist manuell auslösbar, während der
Entwicklung zusätzlich bei Push auf den Benchmark-Branch. Keine Veröffentlichung.

## Lastmodell

Je 3,032 Mbit/s (3 Mbit/s Video + 32 kbit/s Audio), 1200 Byte Nutzdaten pro Paket,
monotoner Zeitplan, Sequenz und Zeitstempel im Payload, zufälliger synthetischer Inhalt.
Der Empfänger prüft Inhalt, Sequenzen und Absender; jedes 100. Paket erhält ein kleines
Echo zur RTT-Messung. Keine echten RTP-/WebRTC-/ICE-/DTLS-SRTP-Sitzungen oder Videoencoder.

- idle-empty: keine Client-Verbindungen.
- idle-connected: zwei WSS-Verbindungen, zwei TURN-Allokationen mit ChannelBind, keine Nutzdaten.
- single: eine TURN-Allokation je Stream, UDP-Peer direkt; TURN-Client-Anbindung über UDP/TCP/TLS.
- dual: zwei TURN-Allokationen je Stream, beide am selben coturn; beide Clients nutzen den
  jeweiligen Transport. Medien durchlaufen zwei Allokationen, nicht zwei öffentliche Server.
  Serverbandbreite und CPU können dadurch höher ausfallen; interner Relay-Verkehr muss nicht
  in den Netzwerkinterface-Zählern auftauchen.

Aktuell begrenzt coturn max-bps auf 1.000.000 Byte/s pro Allokation und bps-capacity
auf 8.000.000 Byte/s gesamt. Coturn reserviert Bandbreite beim Allocate; acht duale Streams
können daher schon beim Setup auf Fehler 486 treffen. Keine Limits werden für die Messung erhöht.
capacity_rejected dokumentiert diese Grenze, ohne fehlende Lastwerte als Null darzustellen.
Ein Fehler 486 allein identifiziert nicht sicher, welche Quote greift.

## Messmethodik und Ergebnisse

Frischer Container je Profil, internem Docker-Bridge-Netz, generierte Laboridentitäten und
TLS-Zertifikate; kurzlebige Testgeheimnisse in einem hostseitig privaten temporären Verzeichnis.
Der separate Testcontainer nutzt den bestehenden TURN-Testadapter. Die WSS-Verbindungen bleiben
während des Profils geöffnet. Host-Monitor misst ausschließlich die Relay-cgroup (inkl. Python,
coturn und init), nicht den Generator. Stichproben alle ca. 250 ms, Messfenster vom Startsignal
bis Ende der aktiven Phase (kurze Start-/Abtastabweichung), Nachlauf zur Paket-/Echoerfassung.
CPU = Delta usage_usec / reale Messdauer, 100 % = ein Kern; Throttling separat.
RAM = memory.current inklusive Cache, zeitgewichtetes Mittel und Stichprobenmaximum;
memory.peak wenn verfügbar zusätzlich seit Containerstart (einschließlich Setup).
pids.current = Tasks inkl. Threads, keine reine Prozesszahl. OOM-Kills und RestartCount.
Netzwerkzähler /proc/PID/net/dev (falls lesbar), exklusive Loopback, können fehlen;
Nutzdatenrate wird unabhängig anhand gesendeter/empfangener Pakete berechnet.
Paketverlust = fehlende eindeutige Nutzdaten / gesendete Nutzdaten nach Drain-Fenster.
Jitter = RFC-3550-artige geglättete Transitzeitdifferenz, Mittel über Streams;
RTT p50/p95 aus Echoantworten. Keine Internetlatenz, keine separate Einweg-Uhrensynchronisation.
Image-Größe = Docker Image Inspect Size (unkomprimierte Image-Größe, nicht Registry-Download).

Ausgabe: results.csv (Profilwerte), results.json (Metadaten, Einzelstreamdaten, RTT-Samples,
cgroup-Zeitreihe), report.md (Tabelle), charts.svg (CPU/RAM/Durchsatz).
GitHub Actions lädt diese als Artefakt je Transport hoch. Die Logzeilen BENCHMARK enthalten
jeweils einen Profildatensatz. Keine Tokens/Medien im Bericht. Die temporären Container und das
eigene Netz werden bei regulärem Ende oder Fehler entfernt; bei SIGKILL/Hostabsturz kann
manuelles Aufräumen der eindeutig benannten babycam-bench-* Objekte nötig sein.

Status: ok = keine Generator-/Integritätsfehler, mindestens 95 % Soll-Senderate,
höchstens 1 % Verlust und mindestens 94 % Soll-Empfangsrate (nur vorläufige Benchmarkgrenzen);
underload = Generator zu langsam, loss_or_low_throughput = gemessene Einschränkung,
capacity_rejected = abgewiesene Allokation, error/traffic_error/relay_failure = Fehler.
Nicht-ok außer capacity_rejected führen zu einem fehlgeschlagenen Workflow, Teilergebnisse
werden trotzdem gespeichert. Keine Kapazitätsgarantie.

## Grenzen

CI-VMs können unterschiedliche CPU-Modelle und Nachbarlast haben; Vergleich von TCP/TLS/UDP
aus getrennten Runnern nur orientierend. Zielservermessung auf identischer Hardware mit
Wiederholungen erforderlich. Bridge-Netz isoliert den Test, bildet aber weder Compose-Hostnetz
noch NAT, Internet/WLAN-Client-Isolation, Firewall, Langzeitbetrieb, echte Medien oder
ARM64-Laufzeittests ab. Eine Kapazitätsgrenze durch coturn-Quoten ist kein CPU-/RAM-Limit.
