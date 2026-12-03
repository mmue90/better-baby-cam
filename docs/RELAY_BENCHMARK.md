# Relay-Benchmark – erste CI-Messreferenz

Stand 03.12.2026. [GitHub Actions Run 47077753907](https://github.com/mmue90/better-baby-cam/actions/runs/47077753907) am Benchmark-Commit `609337aa294731605139d817e42d3581766adef5`. Gemessen: coturn 4.19.2, x86_64, AMD EPYC 9V74, drei getrennte GitHub-Runner, je 8 s aktive Phase, 1 CPU/256 MiB/64 Tasks, internes Docker-Bridge-Netz. Nutzdaten 3,032 Mbit/s je Stream, 1200 Byte/Paket. [Methodik und lokale Ausführung](../server/benchmarks/README.md).

**Ergebnis:** 27 erfolgreich gemessene Profile (6 Leerlauf, 21 Last), 3 erwartete Kapazitätsablehnungen (je 8 Dual-Relay-Streams). Keine beobachteten Nutzdatenverluste, OOM-Kills oder Neustarts in den gemessenen Profilen. Alle drei Jobs erfolgreich. Acht einfache oder vier doppelte Relay-Streams funktionieren für diese kurze Messung. Bei den acht doppelten Streams wurden jeweils vier Stream-Paare allokiert; weitere Allokation mit TURN-486 abgelehnt. Die bestehende Bandbreitenreservierung (1.000.000 Byte/s pro Allocation, 8.000.000 Byte/s gesamt) erklärt die Grenze plausibel; der Fehlercode allein identifiziert die Quote nicht. Limits unverändert.

CPU: Leerlauf 2,195–2,760 % eines CPU-Kerns; Maximum der Profilmittel 10,695 % (8 TLS Single). RAM: Profilmittel 28,580–34,540 MiB; höchster cgroup-Peak seit Containerstart 57,715 MiB. Image-Größe Docker Inspect: udp: 45234765 Bytes; tcp: 45234720 Bytes; tls: 45234702 Bytes (ca. 45,23 MB nach Docker-Größenangabe; kein komprimierter Registry-Download). RTT lokal inklusive Generator-/Scheduler-Einflüssen, keine Internetlatenz.

| Transport | Route | Streams | Status | Empfangen Mbit/s | CPU % (1 Kern) | RAM Ø MiB | RAM Peak seit Start MiB | Verlust % | RTT p95 ms |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| udp | idle-empty | 0 | ok | – | 2.195 | 28.58 | 51.902 | – | – |
| udp | idle-connected | 0 | ok | – | 2.215 | 29.508 | 52.824 | – | – |
| udp | single | 1 | ok | 3.032 | 3.122 | 29.431 | 52.789 | 0 | 3.222 |
| udp | single | 2 | ok | 6.065 | 3.556 | 30.191 | 53.395 | 0 | 3.274 |
| udp | single | 4 | ok | 12.13 | 4.572 | 31.57 | 54.738 | 0 | 3.343 |
| udp | single | 8 | ok | 24.259 | 6.424 | 34.474 | 57.426 | 0 | 3.496 |
| udp | dual | 1 | ok | 3.032 | 3.437 | 29.497 | 52.855 | 0 | 3.204 |
| udp | dual | 2 | ok | 6.065 | 4.263 | 30.222 | 53.59 | 0 | 3.282 |
| udp | dual | 4 | ok | 12.13 | 6.117 | 31.553 | 54.781 | 0 | 3.318 |
| udp | dual | 8 | capacity_rejected | – | – | – | – | – | – |
| tcp | idle-empty | 0 | ok | – | 2.734 | 29.162 | 51.766 | – | – |
| tcp | idle-connected | 0 | ok | – | 2.734 | 29.881 | 52.586 | – | – |
| tcp | single | 1 | ok | 3.032 | 3.818 | 29.91 | 52.637 | 0 | 6.399 |
| tcp | single | 2 | ok | 6.065 | 4.294 | 30.152 | 53.117 | 0 | 6.494 |
| tcp | single | 4 | ok | 12.13 | 5.436 | 31.859 | 54.734 | 0 | 6.614 |
| tcp | single | 8 | ok | 24.259 | 7.678 | 34.511 | 57.211 | 0 | 6.811 |
| tcp | dual | 1 | ok | 3.032 | 4.442 | 29.99 | 52.449 | 0 | 6.395 |
| tcp | dual | 2 | ok | 6.065 | 5.216 | 30.81 | 53.465 | 0 | 6.544 |
| tcp | dual | 4 | ok | 12.13 | 7.409 | 32.016 | 54.844 | 0 | 6.628 |
| tcp | dual | 8 | capacity_rejected | – | – | – | – | – | – |
| tls | idle-empty | 0 | ok | – | 2.76 | 29.209 | 51.812 | – | – |
| tls | idle-connected | 0 | ok | – | 2.831 | 30.05 | 52.766 | – | – |
| tls | single | 1 | ok | 3.032 | 4.314 | 30.052 | 52.734 | 0 | 6.448 |
| tls | single | 2 | ok | 6.065 | 5.003 | 30.819 | 53.371 | 0 | 6.506 |
| tls | single | 4 | ok | 12.13 | 6.965 | 32.307 | 54.797 | 0 | 6.672 |
| tls | single | 8 | ok | 24.259 | 10.695 | 34.54 | 57.715 | 0 | 7.071 |
| tls | dual | 1 | ok | 3.032 | 5.133 | 30.274 | 52.852 | 0 | 6.437 |
| tls | dual | 2 | ok | 6.065 | 6.668 | 30.98 | 53.617 | 0 | 6.602 |
| tls | dual | 4 | ok | 12.13 | 10.359 | 32.647 | 55.332 | 0 | 6.65 |
| tls | dual | 8 | capacity_rejected | – | – | – | – | – | – |

Die GitHub-Artefakte enthalten Rohdaten, CSV und Markdown (Aufbewahrung 30 Tage). Der Folgecommit erweitert Berichtstests, SVG-Diagramme und Versions-/Revisionsmetadaten und schützt das temporäre Hostverzeichnis. Wiederholung siehe Workflow. Die obigen Zahlen gelten exakt für den referenzierten ersten Lauf, nicht für die Folgeversion oder Zielhardware.

**Keine Freigabe:** kurze synthetische Last, keine echte WebRTC-/WLAN-/NAT- oder Hostnetz-Messung, keine ARM64- oder 72-h-Abnahme. CPU- und RAM-Grenzen zunächst 1 CPU/256 MiB belassen; auf Zielhardware wiederholen, einschließlich Langzeitbetrieb und Sicherheitsprüfung. Die 8-Dual-Grenze erfordert eine getrennte Quotenentscheidung, wenn mehr als vier gleichzeitige doppelt weitergeleitete Streams benötigt werden.
