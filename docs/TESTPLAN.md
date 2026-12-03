# Testplan

Vollständige Abnahmetests offen; Teilnachweise siehe Laborprotokolle. Zielwerte sind vorgeschlagen, soweit nicht verbindlich in REQUIREMENTS.md.

  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  ID                Bezug             Test                                               Erwartung
  ----------------- ----------------- -------------------------------------------------- --------------------------------------------------------------------------------------
  T01               R01/R02           1080p25 H.264 und Opus                             Auflösung, FPS und Audio am Empfänger messen

  T02               R03               Internet trennen                                   LAN vollständig funktionsfähig; kein externer Verkehr in LOCAL_ONLY

  T03               R04               Client Isolation aktivieren                        Relay-Verbindung mit eingerichtetem Server

  T04               R05               Router entfernen                                   Direkt-AP funktioniert

  T05               R06/R07           Fremdclient, Replay, SDP-Manipulation              Alle abweisen; kein Medienzugriff

  T06               R08               WLAN trennen                                       Warnung ≤4 s, Alarm ≤6 s ab letztem gültigen Heartbeat

  T07               R09/R10           Bewegung und Ton einzeln auslösen                  Beide Medien starten; Ziel \<1 s bei bestehender Sitzung

  T08               R10/R18           Ruhezustand und Nachlauf                           Keine Medien-RTP-Nutzdaten im Leerlauf; keine Aufzeichnung

  T09               R11               Lux-Schwellen überschreiten                        Hysterese und Verzögerung korrekt; kein falsches Bewegungsereignis durch Umschaltung

  T10               R12               Nachtbetrieb mit definiertem Ereignisprofil        ≥8 h Ziel; Profil und Messwerte protokollieren

  T11               R13               USB-C unter Last an-/abstecken                     Kein Neustart oder Verbindungsabbruch

  T12               R14               Akkustand und Sensorfehler                         Alle Geräte angezeigt; ungültige Werte als unbekannt

  T13               R15               Mindestens zwei Kameras verbinden                  Unabhängige Zustände und Alarme, Ereignispriorisierung

  T14               R16               App Vorder-/Hintergrund                            Alarmierung und Einschränkungen dokumentiert

  T15               R17               Stückliste prüfen                                  Ist-Kosten dokumentiert; keine Sicherheitsabstriche

  T16               R19               Elektrische, thermische und IR-Prüfung             Fachgerechte Bewertung und dokumentierte Freigabe

  T17               R08/R09           Kamera/Mikrofon/Prozess gezielt ausfallen lassen   Fehler ≤3 s Ziel; Wiederanlauf, kein falscher READY-Status

  T18               R02/R08           72 h Dauerlauf                                     Keine unbeabsichtigten Ausfälle; Ressourcen und Temperatur protokolliert

  T19               R02               AV-Latenz messen                                   Video \<500 ms und AV-Versatz \<100 ms als Ziel
  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## T20 – Mechanische Passprobe USV-Direktmontage (D02/O15/R19)

Status: offen. Vor Inbetriebnahme ohne Akkus und Netzteil prüfen: Ausrichtung der vier Pogo-Pins, 58-mm-Lochabstand, Abstandshalterhöhe und Federweg, sichere Kontaktflächen, Bauteilfreiheit, Kurzschlussfreiheit, Stabilität und gegebenenfalls nichtleitende Abstützung. Anschließend elektrische Prüfung von Polarität, I²C-Pegeln und Versorgung unter Last; WLAN-Reichweite im montierten Zustand prüfen. Bei Fehlschlag separate Montage als Rückfalloption prüfen. Keine Herstellerfreigabe unterstellt.

Je Durchführung dokumentieren: Datum, Hardware-/Softwareversion, Aufbau, Messmittel, Soll/Ist, Ergebnis, Logs ohne sensible Inhalte, Abweichungen und Wiederholung. Keine Freigabe allein aufgrund dieser Planung.

## T21 – Reproduzierbare Grundinstallation (D11/D12/O13)

Offen auf Zielhardware: leere SD-Karte mit Imager vorbereiten; arm64/Trixie prüfen; Bash-Skript zweimal ausführen; Paketinstallation, venv-Importe, CLI-Versionen, SSH nach Neustart und unveränderte WLAN-Konfiguration prüfen. Fehler müssen einen Nichtnull-Exitcode liefern. Keine aktiven Babyfon-Dienste und keine simulierte Bereitschaft.

## T22 – Ressourcenreserve arm64 (D11/O03)

Offen: MemAvailable, PSS, CPU, Temperatur, Swap und Energie im Leerlauf, bei lokaler Erkennung, Full-HD-WebRTC und TURN sowie im 72-h-Dauerlauf messen. Vorläufiges Ziel: mindestens 80 MiB MemAvailable unter regulärer Maximallast; kein OOM oder latenzerhöhendes Swapping. 32 Bit nur bei Bedarf unter identischen Bedingungen vergleichen.
## Android-Erweiterung T23–T38

Siehe [Android-Testplan](ANDROID_TESTPLAN.md). Vollständige Abnahmetests offen; konkretisiert T14 sowie Netzwerk-, Sicherheits-, Medien- und Dauertests. Erster manueller Laborlauf auf Pixel 9a: siehe [Android-Testresultate](ANDROID_TESTRESULTS.md). T37/T38 ersetzen ausschließlich die früher kollidierenden Android-IDs T21/T22.

T36 (D16): GitHub-Prerelease und Installation teilweise nachgewiesen; unabhängige Prüfsummen- und Updateprüfung offen.

## Alpha-2-Netzwerk-Labor T39–T44

Siehe [Android-Testplan](ANDROID_TESTPLAN.md) und [Netzwerkspezifikation](NETWORK_SECURITY_ALPHA2.md). Alle offen; mTLS/Discovery, echte HB-/ACK-Verbindungen, Replay-/Schema-/Limit-Prüfungen, reale Hintergrundtests und Schlüsselablage. Keine Produktabnahme.

## Externer Relay – Teiltests zu T03/T05/T06/T18

Relay CI: Konfiguration, Authentifizierung, Routing, Spoofing, Credential-Ausgabe, Docker-Start, STUN-Binding, WSS/TLS und coturn-Prozessausfall. Ergebnisse im Aufgabenbranch; echte TURN-Allokation/Medienweiterleitung, ACL/Firewall-Negativtests, WLAN-Isolation, Peer-E2E, Dauerlauf und ARM64-Runtime bleiben offen. Keine Abnahme.

TURN-Protokollintegration (T03/T05/T06): [Testmatrix und Ausführung](../server/tests/README.md). Echte UDP-Allocations über UDP/TCP/TLS, Permission/ChannelBind, bidirektionale Daten, Refresh/Release, falsche/abgelaufene Credentials, IP-Sperren, Benutzerquote und Relay-zu-Relay im isolierten Docker-Netz. CI-Ergebnis separat; reale WLAN-Isolation, NAT/Firewall und WebRTC-E2E bleiben offen.

Coturn-Versionswechsel: sämtliche TURN-Integrationstests als Regression, tatsächliche Binary-Version und geschlossene administrative Ports zusätzlich prüfen. [Testmatrix](../server/tests/README.md). AMD64-CI getrennt vom ARM64-Laufzeitnachweis; keine Abnahme.

Ressourcenbenchmark des externen Relays (Teilnachweis T03/T18/T19, R17): [Benchmark-Suite](../server/benchmarks/README.md), CPU/RAM/Durchsatz/RTT/Verlust über synthetische Nutzdaten, Leerlauf und 1/2/4/8 Streams, UDP/TCP/TLS und einfache/doppelte Relay-Pfade. CI-Ergebnisse getrennt von Zielhardwaremessung; keine Abnahme.

Erste CI-Messreferenz: [RELAY_BENCHMARK.md](RELAY_BENCHMARK.md). 27 messbare Profile erfolgreich, drei 8-Dual-Profile durch Allocation-Quote abgewiesen. Keine Abnahme; Zielhardware und Langzeittest offen.
