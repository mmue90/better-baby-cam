# Änderungshistorie

## Android – stabiler Debug-Updatepfad (04.12.2026)

- Separater manueller main-Workflow für dauerhaft signierte Debug-APKs, unveränderte .debug-App-ID, eigener fortlaufender VersionCode, Signatur-/Fingerprint-/Paketprüfung und SHA-256. Build und Schlüsselzugriff getrennt; gewöhnliche CI mit temporärem Signiertest. Setup und einmalige Migration dokumentiert; echter Signierworkflow und Gerätetest offen. Kein Release.

## Android Alpha 2 – Abschnitte 4/5 (04.12.2026)

- WLAN-gebundene mDNS-Suche ab API 33, explizite Übernahme von provisionierten Server-Adresshinweisen, manuelle IPv4 bleibt. Benachrichtigung als Standard-Ausgabekategorie, Wecker optional; Verzögerung bis 8 h. Flüchtiges begrenztes Langzeitprotokoll mit Text-Export und Build-Revision. Neun neue JVM-Testmethoden einschließlich zwei echter Python-WSS-Interop-Tests. Gerätetestablauf und historische Vibrationseinstellung dokumentiert.
- PR #17 gemergt. Keine Wire-/Simulator-Änderung, keine echte Medienübertragung, kein Release. CI und reale Android-NSD-/Hintergrund-/Sicherheitsprüfung getrennt; sporadische HB/ACK-Aussetzer offen.

## Android Alpha 2 – Akkuwarnung (04.12.2026)

- Je WSS-Kinderclient Akkuwarnung <=20 %, kritisch <=10 % und unbekannt; 6-s-Erststatusfrist, keine veralteten Werte, separate Anzeige externer Versorgung/Laden. Warnung in UI/Benachrichtigung/Log, 30-s-Wiederholung mit Vorrang für 2-s-Link-/Sensoralarm. Labor-Grenzwerte, kein Wire-/Simulator-Umbau. 10 zusätzliche JVM-Testmethoden inkl. Python-Interop; CI-/Gerätetest separat.
- Vibration nach direktem VibratorManager weiterhin negativ gemeldet; keine erneute API-Änderung, Systemdiagnose offen. Kein Release.

- Android Alpha 2: zweiter Vibrations-Korrekturversuch nach weiterhin fehlender Ausgabe laut Nutzer. Direkter VibratorManager.vibrate-Aufruf mit CombinedVibration und USAGE_ALARM ab API 33, passender Cancel-Pfad und unterscheidbare Diagnose. Ein zusätzlicher JVM-Test für Diagnose; Android-Gerätetest offen. Kein Release.

## Android Alpha 2 – Korrektur Alarmvibration

- Alarmvibration explizit als USAGE_ALARM klassifiziert, VibratorManager ab API 31, AudioAttributes-Fallback unter API 33. Ton- und Vibrationsanforderung getrennt ausgewertet, Fehler/Anforderungsstatus in App und Testprotokoll sichtbar. Keine Umgehung von Systemeinstellungen; keine Bestätigung der physischen Ausgabe durch API-Rückkehr. Fünf neue JVM-Tests, erneuter Gerätetest nach Nutzermeldung fehlender Vibration offen. Kein Release.

## Android Alpha 2 – Abschnitt 3: Adressspeicherung

- Android Alpha 2 Abschnitt 3: manuelle WSS-Testserveradressen lokal speichern und vorausfüllen; Zuordnung an Laboridentität und Peer-Pin, Löschen mit Laboridentität. Fünf zusätzliche JVM-Tests; Android-Persistenztest offen. Kein Release.

## Android Alpha 2 – Abschnitt 3 (Entwicklungsstand)

- WSS-Netzwerktransport auf authentifiziertem TLS-Socket, Java-WebSocket 1.6.0, WLAN-Bindung, Sendebestätigung/Queues/Fristen, unabhängige RemoteCamera-Sitzungen, connectedDevice-FGS und manuelle Serverauswahl. Simulierter Akku-/Ereignisstatus. 9 neue JVM-Testmethoden inkl. Python-Interop; CI/Release-Testumgebung ergänzt.
- Keine Server-/Wire-Änderung, keine Medien oder Discovery, keine Versionsänderung/Release. Reale Android-/WLAN-/Hintergrundprüfung offen; siehe docs/ANDROID_NETWORK.md.

## Simulator Alpha 2 – temporärer Windows-/WSL-Betrieb

- Dokumentation der im manuellen Android-Labortest am 03.12.2026 erfolgreichen, auf LAN-IP/Testsubnetz und TCP-Ports beschränkten Hyper-V-Firewallfreigabe sowie ihres manuellen Rückbaus. Keine Änderung der Launcher oder Firewallautomatisierung.

- PowerShell-Start-/Stoppskripte und WSL-Launcher für 1–4 Simulatoren; bestehende Labor-PKI wird wiederverwendet, Initialisierung nur explizit, Vorprüfung von LAN-Adresse, Serververzeichnissen, IDs/Ports und Docker Engine. Stoppen auf reservierte Simulatorprojekte begrenzt. Keine Änderung am Wire-Vertrag, keine dauerhafte Dienstkonfiguration, kein Deployment.
- Automatisierte Vorprüfungs-/Syntax-Tests ergänzt; reale Windows-/WSL-/WLAN- und Android-Validierung offen. Anleitung: simulator/windows/README.md.

## Externer Relay – Ressourcenbenchmark (Entwicklungsstand)

- Separater synthetischer TURN-Benchmark für GitHub Actions und Linux-Docker-Hosts, cgroup-v2-Messung, Leerlauf und 1/2/4/8 Streams mit UDP/TCP/TLS sowie einfacher/doppelter Relay-Strecke. CSV/JSON/Markdown/SVG, keine Änderung am Runtime-Image oder Ressourcenlimits. Erste CI-Messreferenz: 27 gemessene Profile erfolgreich, drei 8-Dual-Profile wegen TURN-486 nicht messbar. Siehe docs/RELAY_BENCHMARK.md. Keine Produktabnahme; Zielhardwaremessung offen.

## Externer Relay – coturn 4.19.2 (Entwicklungsstand)

- Debian-coturn 4.6.1-2 durch festgelegten Upstream-Quellbuild 4.19.2 ersetzt. Multi-Stage, optimierter Build, keine externen DB-Treiber. Konfiguration an aktuelle CLI/DTLS-Optionen und IPv6-Bereichsprüfung angepasst; bestehende Ports, Zugangsdaten und Quoten unverändert.
- Versionsprüfung und administrative Port-Negativtests ergänzt. CI-Regression siehe Actions; ARM64-Runtime, vollständige CVE-Prüfung, Ressourcenmessung und Produktfreigabe offen.

## Externer Relay – TURN-Protokollintegration (Entwicklungsstand)

- Echte coturn-Integrationstests mit UDP-Relay über UDP/TCP/TLS, WSS-Credentials, Permissions, ChannelData, Refresh, Release, IP-Sperren, Benutzerquote und Relay-zu-Relay. Isoliertes Docker-Netz, synthetische Daten; zusätzliche CI-/GHCR-Prüfstufe. Erster CI-Lauf deckte fehlerhafte IPv6-Sperrregel auf (auch erlaubte IPv4-Peers blockiert). Korrektur der coturn-Bereichsdefinitionen unter Erhalt der IPv6-Sperre; Tests berücksichtigen coturn-Löschtimer. Keine Abnahme; Ergebnisse siehe Actions.

## Externer Relay – 03.12.2026 (Entwicklungsstand)

- Erster WSS-Rendezvous-/coturn-Container mit statischen Labor-Zulassungen, TURN-Credentials, Compose, CI und manuellem GHCR-Workflow. Keine Änderung an Clients oder Simulator. Tests vorgesehen, keine Produktfreigabe oder Veröffentlichung. O05/O06/O11/O12 offen bzw. teilweise umgesetzt.

## Android Alpha 2 – Abschnitt 2 (Entwicklungsstand)

- Labor-PKI-Import mit lokalem Fingerprint-Abgleich, AndroidKeyStore-AES-GCM-Container, Verwaltungsoberfläche, TLS-1.3-Kontext mit gepinnter Serverprüfung und Prüfung der Client-Authentifizierung implementiert. 12 neue JVM-Testmethoden; Abschnitt 1 laut Nutzer erfolgreich gemergt.
- Keine Änderung am Simulator/Wire-Vertrag oder der App-Version; keine Netzwerkberechtigung und kein WSS-Adapter. Geräte-/Android-Provider-Interop und T39/T44-Abnahme offen. Kein Release.

## Android Alpha 2 – Abschnitt 1 (Entwicklungsstand)

- Transportneutrale Sitzungsüberwachung und strikter Lab-v1-JSON-Codec implementiert; interne Simulation verwendet jetzt Hello, HB/ACK und Status über dieselbe Schicht. Gson 2.13.2 festgelegt; zusätzliche Codec-/Sitzungstests.
- Keine Netzwerkberechtigung, kein WSS/mTLS, keine Änderung des Wire-Vertrags oder Simulatorcodes. CI- und Geräteprüfung siehe Aufgabenbranch; Alpha-2-Release erst nach Integration.

## Simulator Alpha 2 – Integrationstests

- Automatisierte TCP/TLS/WSS-Teiltests T39/T41/T42/T44 mit temporärer individueller PKI, realem Simulatorprozess und negativem Zertifikats-/Protokolltest; Docker-Smoke-Test in CI. Ergebnis siehe GitHub Actions, keine Gerätefreigabe. Keine Änderung des Wire-Vertrags.

## Simulator Alpha 2 – 03.12.2026

- Erster Laborserver unter simulator/ (D19/O21): TLS 1.3/mTLS, SPKI-/SAN-/EKU-Prüfung, DNS-SD, Lab-v1-Status/HB/ACK, lokale Fehlersteuerung, PKI-Werkzeug und Docker Compose.
- Keine Änderung am Wire-Vertrag, Android-Code oder Produkt-IPC. D19 bleibt vorgeschlagen. Automatisierte Teiltests ergänzt; reale WLAN-/Android-/Sicherheits- und Ressourcenprüfungen T39–T44 offen.

## Netzwerk-Spezifikationsentwurf Alpha 2 – 03.12.2026

- D19 vorgeschlagen: separates WSS-/TLS-1.3-mTLS-Laborprofil, Peer-Pins, DNS-SD/WLAN-Bindung, Wire-Vertrag, HB/ACK/Status, Limits und Wiederverbindung. T39–T44 ergänzt (offen).
- Übergabe an separate Simulatorentwicklung dokumentiert; Produkt-Ed25519/QR/WebRTC-Entwurf bleibt bestehen. O05/O06/O11 und Sicherheitsreview weiterhin offen.
- Keine Server-/App-Implementierung, kein Build, kein Release, keine Tests ausgeführt; keine Hardware-/IPC-Änderung.

## Wartung und Android-Testlauf – 03.12.2026

- Alle sechs GitHub Actions auf verifizierte Node.js-24-Versionen aktualisiert und per Commit-SHA fixiert. SDK 35, Gradle 8.9, JDK 17, Kotlin und Python unverändert; CI-Neulauf noch zu prüfen.
- ID-Kollisionen bereinigt: Android D11→D17, D12→D18, T21→T37, T22→T38. Kinderclient-IDs bleiben unverändert; historische Einträge bleiben erhalten.
- Android 0.1.0-alpha.1 veröffentlicht; CI erfolgreich vor Wartungsänderung. Manueller Laborlauf auf Google Pixel 9a mit GrapheneOS (laut Nutzer aktuell): 10/12 qualitative Teiltests bestanden; genaue OS-Buildnummer, Vibration und Langzeittest offen. Siehe docs/ANDROID_TESTRESULTS.md.
- Keine App-Code- oder Versionsänderung, kein neuer Release, keine Produktfreigabe.

## CI-Korrektur – 03.12.2026

- Android-CI und Release-Workflow installieren explizit SDK 35, Build-Tools 35.0.0 und platform-tools statt des nicht mehr verfügbaren Pakets tools.
- Python-Einstiegspunkt formatiert; Versionstest verwendet installierte Paketversion statt veralteter Konstante.
- Keine Änderung an Hardware, App-Version oder Wire-Protokoll; Build-/Gerätevalidierung und Release ausstehend.

## 0.2.2-dev -- 01.12.2026 (Android-Laborprototyp)

- Android-App 0.1.0-alpha.1: lokale Simulation zweier Kameras, HB/ACK-Zeitlogik, Foreground Service, Alarmton/Vibration, Zeitgebermessung und Testoberfläche.
- 10 Kotlin-Unit-Tests und Android-CI mit Debug-APK; GitHub-Release-Workflow mit stabiler PKCS12-Signatur, APK-Prüfung und SHA-256. D16 GitHub-Verteilung beschlossen; technische Signier-/Build-Details vorgeschlagen. O21 teilweise umgesetzt, T21/T28/T30 teilweise als Testcode vorgesehen; keine Abnahme.
- Keine echte Kamera, Netzwerkberechtigung, Medien, Pairing oder produktive Überwachung. Kein automatischer Start nach Prozessverlust. Kein Release erstellt, kein Android-Build oder Gerätetest lokal ausgeführt.

## 0.2.1-dev -- 01.12.2026

- D11/D12 beschlossen: arm64/Trixie und Imager + Bash.
- O13: Grundinstallationsskript und Installationsanleitung ergänzt; keine Dienstaktivierung.
- T21/T22 für Installation und Ressourcenmessung ergänzt. Hardwaretests offen.
- Softwaregrundlagen für Konfiguration und IPC ergänzt; keine Medienübertragung oder Hardwareansteuerung.
## 0.2.1-dev -- 30.11.2026 (Konzeptentwurf)

- Android-Konzept und Testplan ergänzt; D11–D15, O16–O21, T21–T35 vorgeschlagen.
- Architektur, Protokoll, Sicherheit, Roadmap und Dokumentenindex verknüpft. Direkt-AP-Rolle am Kinderclient als Variante, keine Wire-Änderung beschlossen.
- Keine Android-Implementierung, kein Build oder Test durchgeführt; keine Migration, Freigabe oder Release.

## 0.2.0-dev -- 29.11.2026 (Entwurf)

- O13 teilweise umgesetzt: Repository-Struktur, Python-Paket, Einstiegspunkte, Smoke-Tests, VS-Code-Konfiguration und CI-Entwurf.
- Dokumentation nach docs/ und Stücklisten nach docs/hardware/ verschoben; README und CHANGELOG im Stamm.
- Keine Hardwarefunktion implementiert; Installationsskripte und systemd-Dienste bleiben offen. Keine Freigabe oder Release.

## 0.1.1 -- 25.11.2026

- D02 beschlossen: UPS HAT (D) direkt am Pi Zero 2 W, Pogo-Pins 2/9/3/5 und zwei GPIO-nahe Befestigungslöcher.
- K08 aktualisiert; K12 nur Rückfalloption (nicht in regulärer Stückliste kalkuliert); K31 Montageprüfung ergänzt.
- O15 und T20 für mechanische Passprobe ergänzt; O01 und elektrische Validierung bleiben offen.
- Migration: bisherige USB-Stromversorgung und separate I²C-Leitungen zur USV im regulären Aufbau durch Pogo-Kontakte ersetzen. Keine parallele Einspeisung.
- Keine Implementierung, Messung oder Herstellerfreigabe bestätigt.

## 0.1.0 -- 25.11.2026

-   Anforderungen und bisherigen Kinderclient-Entwurf in 13 zentrale Dateien überführt.
-   Stückliste, GPIO, Architektur, Sicherheits- und Protokollentwurf, Planung und Tests dokumentiert.
-   Elternclient-Stückliste ausdrücklich als Kandidatenliste ohne Preisfreigabe geführt.
-   Netzwerkmodus von Medienroute sowie Akkuladestatus von Warnstufe getrennt; Tasteraktionen eindeutig auslösen; offene Sicherheitsfragen ergänzt.
-   Keine Implementierung, keine Hardwaremessung, keine Abnahme.

Künftige Änderungen mit Versionsnummer, Datum, betroffenen IDs und Migrationshinweisen erfassen.
