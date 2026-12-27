# Änderungshistorie

## UPS-2 – Energieversorgung und Abschaltung (27.12.2026)

- Pi 0.2.1.dev5 überträgt geschätzten Netz- und Ladestatus an Android ab 0.2.9. Automatisches Herunterfahren bei bestätigter Entladung unter 10 %. [Testplan](docs/UPS_TESTPLAN.md). Hardwareprüfung offen.
- UPS-1 Übertragung, Ausfallwarnung und Wiederanlauf auf Android vom Nutzer bestätigt.

## UPS-1 – Akkustand des Kinderclients (27.12.2026)

- Pi 0.2.1.dev4 liest den INA219 und überträgt die Spannungsschätzung über den authentifizierten Statuskanal. Android 0.2.9 (41) zeigt den Schätzwert je Kinderclient.
- [Installation und Test](docs/UPS_TESTPLAN.md). Hardwareprüfung offen. Keine Änderung an der Kopplung oder Medienfreigabe.

## I4.6.12 – Last und Medienstart im Labor (27.12.2026)

- Kinderclient 0.2.1.dev3, Build I4.6.12-1. Prozessmessung, getrennte native Sender, 16 Opus- und 8 H.264-Einheiten pro Empfänger, asynchroner H.264-Start und gemeinsame Zeitdiagnose.
- Android 0.2.8 (40) mit schnelleren ICE-Nachprüfungen, Empfangsuhr und getrennter Diagnose für Bedienung, Verbindungsverlust und reale Störungen.
- Lastmatrix und Hardwarevergleich. Geräteabnahme offen. Keine Änderung an Protokoll, Hardware oder Medienprofil.

## I4.6.11 – Spurweiser Wiederanlauf im Labor (26.12.2026)

- Android 0.2.7 (39) erfasst RTP-, Decoder- und Rendererfortschritt und die Dauer der Vorschauabdeckung.
- Kinderclient 0.2.1.dev2 mit nativen Warteschlangen, Spurdiagnose, Wiederanlauf und Installationsprüfung.
- WLAN-Vergleich optional. Keine neue Hardware, kein geändertes Nachrichtenformat. Hardwareprüfung offen.

## I4.6.10 – Netzwerkdiagnose im Labor (25.12.2026)

- Android 0.2.6 (38) mit fortlaufendem privatem Diagnosejournal und Gesamtexport.
- Pi mit WLAN-Messung, Laufzeiten der Bestätigungen, Videoprofilen und begrenztem Opus-Puffer.
- Hardwareabnahme offen. Keine Änderung an GPIO, Stückliste oder Wire-Format.

## I4.6.9 – Labor (22.12.2026)

- Android 0.2.5 (37) wartet auf den Stats-Callback und bestätigt ein neues
  Fenster ohne zusätzliches Schlafintervall nach erneuter Prüfung.
- Pi liest pro Empfänger einen konsistenten Nachweis, protokolliert
  Sperrgründe und hält die letzte gültige Auslösezeit im Nachlauf.
- Acht PCM-Blöcke Reserve, nativer Opus-Zulauf und Picamera2-Schlüsselbildanforderung.
- E4 auf Hardware wiederholen. Keine Änderung an GPIO, Stückliste oder ALPN.

## I4.5.7 und I4.6 – Labor (21.12.2026)

- Android 0.2.4 (36), bis zu zehn Ereignisberichte im Arbeitsspeicher.
- Native Videokopie, Fragmentmessung ohne Python-Pad-Probes im Ereignisprofil,
  begrenzte Opus-Wiederholung und asynchroner H.264-Stopp.
- Separate Transportbereitschaft im Labor. Hardwareprüfung ausstehend.

## I4.6 – Planung (21.12.2026)

- WebRTC-Bereitschaft beschlossen, acht Arbeitspakete und vorläufige Latenzziele dokumentiert. Weitere native C-Umsetzungen bei nachgewiesenen Ressourcenproblemen vorgesehen. Keine Laufzeitänderung.

## I4.5 – native Ereignismedien und Fehlerdiagnose (20.12.2026)

- Android 0.2.3 (35) protokolliert Medienstart, fehlende Daten und Abbruchgrund.
- D10c-Audiopfad und seriell wiederverwendbares natives RTP-Gate im Labor.
- Fehlercodes, IPC-Fristen, RTP-Marker und optionale Transport-, Push- und A/V-Messung.
- C2/C3 mit 0.2.2 fehlgeschlagen. [Wiederholung](docs/I45_TESTPLAN.md) offen.

## I4.5.1 – Hardwaretest (20.12.2026)

- A–F auf Android bestätigt. [Pi-Ergebnisse und offene Beobachtungen](docs/I4.md).

## I4.5.2–I4.5.6 – Laborintegration (19.12.2026)

- Android 0.2.2 (34), freiwillige Ereignisvorschau im Vordergrund.
- Neue flüchtige Betriebsarten discard und webrtc mit demselben Analyseprozess,
  eigener Medienauthentifizierung und IPC-v5-Freigaben. Standard locked.
- [Integrierter Prüfplan](docs/I45_TESTPLAN.md) ab I4.5.1 und Ressourcensampler.
  Geräteabnahme offen. Keine Freigabe für unbeaufsichtigten Einsatz.

## I4.5.1 – Sitzungsprüfung (19.12.2026)

- Lokaler Abgleich von Ereignis und aktiver Sitzung im Dauerbetrieb. Encoder und Transport gesperrt. Android unverändert. [Hardwaretest offen](docs/I4.md).

## I4.4 – Hardwareabnahme (19.12.2026)

- A–G bestanden, F zweimal. [Messwerte und offene Beobachtung](docs/I4.md).

## I4.4 – Ereignisfenster, Android 0.2.1 (Versionscode 33), 19.12.2026

- I4.3.1 im Kurztest bestanden. Core übergibt die Quellen an Control. Android zeigt das aktuelle Fenster inklusive Nachlauf. Keine Medienfreigabe. [Teststand und Abnahme](docs/I4.md).

## I4.3.1 – Status bei IPC-Ausfall (18.12.2026)

- Core erneuert IPC_LOST unabhängig vom Wiederholungsintervall. Statusgültigkeit bleibt eine Sekunde. Strengere Auswertung, Regressionstests und [Kurztest für E/F und H](docs/I4.md). Android und Netzwerkprotokoll unverändert. Hardware-Nachtest offen.

## I4.3 – Geführter Verbindungs- und Ausfalltest (18.12.2026)

- [Ablauf A bis H](docs/I4.md) mit zeitgesteuerten Ansagen, kontrollierten Dienstausfällen, Status- und Ressourcenprotokoll sowie Abbruchbehandlung. I4.2.1 auf dem Pi erfolgreich gestartet, Status auf Android sichtbar. I4.3-Hardwareprüfung offen. Keine Änderung an Android oder am Netzwerkprotokoll.

## I4.2.1 – TLS-Start unter systemd (18.12.2026)

- [Control-Dienst](docs/I4.md) verarbeitet den Credential-Modus 0440 über einen anonymen Dateideskriptor. Strenge Prüfung normaler Schlüssel bleibt erhalten. TLS-Prüfung beim Update mit vorhandener Labor-PKI, Regressionstest und Startdiagnose. Android unverändert.

## I4.2 – Android 0.2.0 (Versionscode 32) und Kinderclient-Status (18.12.2026)

- [Statuskanal](docs/I4.md) über mTLS mit eigener systemd-Instanz, getrennter Android-Modus und automatisierte Loopback-Prüfung. Hardwaretest offen.
- Android zuvor 0.1.0-alpha.31 (31). Release-Prüfung akzeptiert dreiteilige Versionen. Labor-Prerelease bleibt manuell.
- Native Pi-Bibliotheken bei Installation und Update bauen und prüfen. D10c verwendet installierte Dateien.

## I4.1.1 – Diagnose der Ereignisweitergabe (18.12.2026)

- [I4-Test](docs/I4.md) erfasst aggregierte Detektorergebnisse und vergleicht Media- und Core-Zeitstempel. Hardwareursache offen. Keine Kalibrierung.

## I4.1 – gemeinsamer Ereignisbedarf (18.12.2026)

- [Dauerhafter Core](docs/I4.md) fasst Motion und VOX einschließlich kurzer Ereignisse und Nachlauf zusammen. Lokaler Integrationstest ohne Senderechte. Pi-Test offen. Kalibrierung auf spätere App-Einstellungen verschoben.

## I2.3.1 – unabhängiger Core-Watchdog (18.12.2026)

- Core meldet Steuerungsfortschritt und Unterbrechungen getrennt. Fünf Ausfalltests mit strenger Instanzprüfung. [I2.4-Dauerläufe](docs/I2.md) über 30 und 120 Minuten vorbereitet. Hardwareprüfung offen.

## I2.3 – Ressourcen und Ausfälle (18.12.2026)

- [Diagnose](docs/I2.md) über /proc und systemd, Auswertung von Core- und Media-Neustart, IPC-Verlust und Watchdog. Nur auf ausdrücklichen Laboraufruf. Pi-Ausfalltests offen.

## I2.1 – unabhängiger Analysestart (18.12.2026)

- [Lokale Dienste](docs/I2.md) warten nicht mehr auf Opus. Vorbereitung bei Bedarf mit begrenzten Wiederholungen, persistentem Registry-Cache, Startdiagnose, Zehnfachtest und Ressourcenmessung. Pi-Wiederholung offen.

## I2 – lokaler Dauerbetrieb (18.12.2026)

- Getrennte systemd-Dienste mit IPC v5, gesperrten Encodern und Fortschrittsprüfung. [Installation und Pi-Test](docs/I2.md) separat, Hardwareprüfung offen. Android bleibt bei Alpha 31.

## I1.1 – VOX-Start (18.12.2026)

- VOX registriert sich erst nach Detektorstart. Eigene Queue mit zehn Blöcken, skalarer Aufwärmmedian, Zeitdiagnose für VOX und Motion. [Hardware-Wiederholung](docs/I1.md) offen.

## I1 – Kinderclient-Integration (18.12.2026)

- [Bestandsaufnahme und gemeinsamer Laborlauf](docs/I1.md) mit Motion, VOX und nativer Übertragung. IPC-Fortschritt und beide Freigaben werden gemeinsam bewertet. Hardwaretest offen.

## Android 0.1.0-alpha.31 und AV2 (18.12.2026)

- Versionscode 31. D10c erfasst RTCP-Sitzungssignale, RTP-Abstände und Empfangsintervalle. Optionaler 60-s-Vergleich mit zwölf Audiopaketen Kapazität. [Messplan](docs/AV1.md), Hardwareprüfung offen.

## Android 0.1.0-alpha.30 (18.12.2026)

- Versionscode von 29 auf 30 erhöht. Damit erhält die erweiterte A/V-Diagnose aus PR #90 eine eigene App-Version für das nächste Obtainium-Update.

## AV1.5–AV1.9 (18.12.2026)

- D10c-Labor um RTCP-Listen, ausgehende RTP-Zuordnung, Android-Audiokorrekturen und optionale Playout-Statistik erweitert. [60-s-Vergleich](docs/AV1.md) auf Hardware offen.

## AV1 – A/V-Diagnose (17.12.2026)

- Optionale D10c-Zeitmessung vom Sensor und ALSA bis RTP und RTCP. Android erfasst Intervallwerte und Medienroute. Physischer Synchronitätstest offen, siehe [Messplan](docs/AV1.md).

## D10c – N4 (17.12.2026)

- Optionaler C-Pfad für ALSA, PCM-Queue, GstApp-Opus und WebRTC-Audio im Referenzlabor. Vergleich auf dem Pi und Validierung des echten Mikrofons ausstehend.

## D10c – N3.1 (17.12.2026)

- Geprüften Android-STOP vor dem Gate-Widerruf markieren, laufende Übergaben abbrechen und Worker-Ende protokollieren. Nachtest auf dem Pi ausstehend.

## D10c – N1.2 (17.12.2026)

- Kapazitätssperren zeitlich vom Shadow-Vergleich trennen. Gate-Version und ersten Widerruf erfassen. Paralleltests und synthetischer Pad-Test ergänzt. Pi-Lauf ausstehend.

## D10c – N1.1 (17.12.2026)

- Shadow prüft Reihenfolge und Gruppengröße und protokolliert bei Sperre die Prüfzeiten und Altersentscheidung am C-Zeitpunkt. Kein Aufweichen der Frischegrenze.

## D10c – Native RTP-Freigabe N1 bis N3 (17.12.2026)

- Optionaler C-Vergleich und direkte GStreamer-Pad-Probe im Android-Labor. Python bleibt Standard. Vier CI-Jobs für c286b17 bestanden, Pi- und Android-Test offen.

## D10c – Native Push-Zeitmessung (17.12.2026)

- Optionaler Labor-Tracer für synchrone GStreamer-Push- und peer-Chain-Aufrufe. Lokaler synthetischer 20-ms-Test bestanden, Zielhardware offen.

## D10c – CPU-Labor (17.12.2026)

- Schlankere procfs-Abfragen, 100 ms Standard, Sampler-Kern und optionale Bindung der Transport- und RTP-Threads. Siehe docs/CHILD_WEBRTC_D10C_PERFORMANCE.md. Pi-Vergleich offen.

## Kinderclient – Runtime-CPU-Diagnose (Entwicklungsstand, 16.12.2026)

- Optionaler externer Thread-/Einzelkern-Sampler im D10c-Runtime-Labor, Korrelation mit Fragmentzeitlinie; CPU-Zeit, beobachteter letzter CPU-Kern und verfügbare Scheduler-Wartezeit. Keine Affinitäts- oder Produktänderung. Unit-Tests ergänzt; CI und Hardwaremessung noch offen.

- 17.12.2026: Ruff-Formatierungsfehler in Thread-Sampler und zugehörigen Unit-Tests gemäß CI-Diff behoben; keine Änderung der Programmlogik oder Testaussagen. Erneute CI-Prüfung ausstehend.
## Alpha 28 – Labor-Referenzstand und P09-Vorbereitung (15.12.2026)

- PR #84 (8c03d860), Netzwerk-/WebRTC-Diagnose und vollständig neu authentifizierte Wiederverbindung in D10c; CI und P01/P04/P07a–d samt Kontrolltest bestanden. 60-min-Lauf ohne vollständigen Reconnect, 23/23 ICE-Nachprüfungen. Details: [Alpha 28](docs/CHILD_WEBRTC_ALPHA28_RESULTS.md).
- P09/T19 physischer Messaufbau, CSV-Vorlage und Offline-Auswertung vorbereitet; Messung offen. Keine Änderung der Laufzeit oder Android-Version; keine Produktfreigabe.

## Android 0.1.0-alpha.5 (Entwicklungsstand, 10.12.2026)

- Identitätsbestand bei Updates: vorhandene gültige Identität vor Einrichtungsdialog erkennen, V1-Datei/Keystore/Signatur unverändert, sichere Fehlerkategorien und Bestandsmarkierung, keine automatische Löschung. Zwei JVM-Tests und echter Android-Emulator-Update-Regressionstest von Alpha 4 mit temporärer Test-PKI. Nutzer meldet Verlust; tatsächliche Ursache noch offen, keine Wiederherstellung bereits gelöschter Daten. VersionCode 5 vorbereitet, kein Release.

## Android 0.1.0-alpha.4 (Entwicklungsstand, 10.12.2026)

- A3b: separates mTLS-/ALPN-Signaling mit synthetischem D10a-Sender, native Android-Decode-/Opus-/ICE-Statistik, begrenzter 15-s-Vordergrundtest und Abbruch. Kein echter Medienzugriff, kein Renderer, keine Aufzeichnung. Sieben neue JVM- und drei Python-Profilmethoden; native Linux-GStreamer-Interop erfolgreich. Erster Kotlin-Compilefehler korrigiert, finale CI und Smartphone/Pi-/WLAN-Test offen. VersionCode 4 vorbereitet, kein Release.

## Lizenzmodell – 10.12.2026

- Nutzerbeschluss: GPL-3.0-or-later (eigener Code), AGPL-3.0-or-later (eigener Relay-/Signaling-Server), CC-BY-SA-4.0 (eigene Doku); Original-Fremdlizenzen bleiben erhalten.
- Lizenztexte, Geltungsbereich, vorläufiges Fremdlizenzinventar, Mitwirkungsregeln, Paket-/Image-/APK-Lizenzdateien und SBOM-/Lizenz-CI ergänzt. Keine Laufzeitlogik, kein Release oder Deployment. Vollständige Artefaktprüfung, AGPL-Quellcodeangebot, App-Lizenzseite und H.264-Patentklärung offen.

## Android 0.1.0-alpha.3 (Entwicklungsstand, 09.12.2026)

- UI gemäß APP_REQUIREMENTS: drei Navigationen, persistente Liste/Raster, Kameradetails, Statusfarben mit Vorrang für Fehler, globaler Alarmstatus, flüchtiger gefilterter Ereignisverlauf und separater Text-Ereigniskanal. Produkt-Pairing/R22/R23, Live-/Vollbild und Vorschau offen. Keine Aufzeichnung.
- Native WebRTC-Empfängerbasis A3a mit gepinntem AAR, recvonly H.264/Opus SDP-Prüfung ohne ICE/Medien; sieben weitere JVM-Methoden, APK-ARM64-/Berechtigungsprüfung. Vorbereitete VersionCode 3, bestehende Release-Signatur unverändert. Zwischenstände hatten fehlende Probe-Methode bzw. Manifest-Lint-Fehler, Korrekturen im Folgecommit. Finale CI und native Gerätetests getrennt. Kein Release.

## 0.2.1-dev – D9e und DEGRADED-Alarm, 09.12.2026

- Nutzerentscheidung: Elternclient-DEGRADED-Alarm erst nach 1 s ununterbrochenem Zustand; Status und andere Fehlerregeln unverändert. D9d zurückgestellt; D9e gezielte lokale Regression mit vorhandenem Runner geplant. Nur Dokumentation, keine Implementierung der Alarmregel oder Produktfreigabe.

## 0.2.1-dev – D9c feste Vollsensor-Geometrie

- Main/Sensor 1640×1232, Lores 320×240, aktiver Vollcrop; gemeinsame Y-Kanal-Kopie und Motion/ROI angepasst. Feste YAML-Werte migrieren, übrige Einstellungen unverändert. D9b entfällt; CI/Hardware noch offen, keine Produktfreigabe.

## 0.2.1-dev – D9a Kamerabildfeld, 08.12.2026

- R01 auf großes unverzerrtes Kamerabildfeld statt zwingend Full-HD geändert. D9b konfigurierbare Auflösungen/Bildausschnitte gestrichen; D9a isolierter Hardware-Runner vorbereitet, lokale SPS-/Syntaxprüfung bestanden. Laufzeit unverändert, Hardware offen.

## 0.2.1-dev – D8e.6 und T18, 08.12.2026

- Nutzerentscheidung: feste 72-h-Dauerlaufvorgabe T18 gestrichen, ID reserviert; abgeleitete Prüfpläne angepasst. D8e.6 als 2-h-Laborlauf mit natürlichen Ereignissen vorbereitet, Runner separat lokal geprüft, Hardware offen. Keine Laufzeitcodeänderung oder Produktfreigabe.

## 0.2.1-dev – D8e.3 gezielte Komponentenfehler, 07.12.2026

- Erststartoptimierung auf Nutzerentscheidung zurückgestellt, D8e.1 teilweise bestanden. Explizite einmalige v5-Laborfehler und zehn neue Softwaretestfälle, separater Hardware-Runner. CI-/Hardwarevalidierung offen, keine Produktfreigabe.

## 0.2.1-dev – D8e.1/2 Hardwareauswertung, 07.12.2026

- Frühereignis während GStreamer-Vorbereitung bestätigt, H.264-PTS-Lücke 240,033 ms mit selektiver Recovery; D8e.1 teilweise bestanden. D8e.2 sechs vollständige fehlerfreie Nachläufe bestanden. Startkoordination erneut prüfen, keine Laufzeitcodeänderung oder Produktfreigabe.

## 0.2.1-dev – D8e Prüfvorbereitung, 07.12.2026

- Kalt-/Frühstart- und Sechs-Zyklen-Prüfplan; separater Runner lokal syntaktisch und per Log-Fixture geprüft. Hardwaretests offen, keine Laufzeitcodeänderung oder Produktfreigabe.

## 0.2.1-dev – D8d Hardwarevergleich bestanden, 07.12.2026

- Fünf fehlerfreie Erststarts mit Videopriorität und Vorinitialisierung; Opus-Nativstart durchschnittlich 25,129 ms. D8d im bisherigen Testumfang abgeschlossen, D8e offen. Langer H.264-Stopp als Prüfpunkt erhalten. Nur Dokumentation, keine Produktfreigabe.

## 0.2.1-dev – D8d Videopriorität und GStreamer-Vorbereitung, 07.12.2026

- H.264 startet vor Opus; einmalige asynchrone GStreamer-Vorbereitung ohne Nutzdaten, explizite Nichtverfügbarkeit bis Erfolg. Separate Zeitdiagnose, keine Lockerung von Sicherheitsgrenzen. Zielhardwareprüfung offen.

## 0.2.1-dev – D8d-diag Hardwareauswertung, 07.12.2026

- Fünf Erststarts, vier fehlerfrei; Starttimeout vor erster PCM-Übergabe in Lauf 1, Recovery erfolgreich. Keine Queuefehler. Vorinitialisierung vorgeschlagen, nur Dokumentation, keine Produktfreigabe.

## 0.2.1-dev – D8d Opus-Diagnostik, 07.12.2026

- Spezifische Opus-Fehlercodes und datensparsame Zyklusdiagnosen, Queue-/Verarbeitungszeitmessungen. Acht Regressionstests; gezielte Hardware-Erststarts offen, keine Parameteränderung oder Betriebsfreigabe.

## 0.2.1-dev – D8d-r2 Hardwarewiederholung, 07.12.2026

- Zwei reguläre Nachläufe ohne unbeabsichtigten Wiederanlauf; drei gestaffelte Starts ohne H.264-PTS-Fehler. Ein Opus-Fehler während erstem H.264-Start, selektive Recovery erfolgreich. Spezifische Codecdiagnose offen. Nur Dokumentation, keine Produktfreigabe.

## 0.2.1-dev – D8d Start-/Stoppkoordination, 07.12.2026

- Gestaffelte Opus-/H.264-Freigaben, STOPPING, begrenzte normale Stopptransaktion, zusätzliche PTS- und native Timing-Diagnose. Sechs Regressionstests; Hardwarewiederholung offen, keine Produktfreigabe.

## 0.2.1-dev – D8d-Wiederholung, 07.12.2026

- Nativer Opus-Test bestanden (100/100 Pakete). Kombinierter Betrieb teilweise bestanden: H.264-PTS-Fehler mit selektiver Recovery und unerwünschter Recovery-Hold nach normalem Stopp. Nacharbeit offen, nur Dokumentation, keine Produktfreigabe.

## 0.2.1-dev – D8d Caps-Korrektur, 07.12.2026

- Erster nativer D8d-Test an StructureWrapper abgebrochen. Direkte Gst.Caps-Formatprüfung und sieben pull()-Regressionstests; Wiederholung auf Zielhardware offen.

## 0.2.1-dev – D8d, 07.12.2026

- Lokale Opus-Pipeline mit separater PCM-Queue, generationsgebundener IPC-v5-Freigabe und unabhängiger Recovery. Softwaretests mit Codec-Double; native Zielhardwareprüfung offen. Keine Netzwerk- oder Betriebsfreigabe.

## 0.2.1-dev – D8c.2 Hardware-Smoke-Test, 07.12.2026

- 90-s-Lauf, zwei IPC-v5-Freigabezyklen mit neuem Token, Quellen/Analysen ohne ungeplante Recovery; Timeout-Start erfolgreich, Cleanup/Exit-Codes/Throttling bestätigt. Opus fehlt erwartungsgemäß; D8d/D8e offen. Nur Dokumentation, keine Produktfreigabe.

## Android-UI – 07.12.2026 (Konzept, APP-R01–APP-R09)

- Beschlossene Navigation, Liste/Raster, gerätespezifische Einstellungen, Kopplung, Statusfarben, Ereignisprotokoll und Verzicht auf ROI-UI dokumentiert.
- Sperrbildschirm-Kameravorschau als plattformabhängiges Ziel; optionale spätere Videoaufzeichnung mit gemeinsamer Aufbewahrungsdauer, R18 unverändert.
- Android-Konzept, Anforderungsindex, Entscheidungsregister, offene Aufgaben und Abnahmekriterien nachgeführt; R21–R24 berücksichtigt. Nur Dokumentation; keine Implementierung, Tests oder Freigabe.

## R22/R23 und zurückgestelltes R24 – 07.12.2026

- Nutzer bestätigt R22/R23 und das grundlegende Umsetzungskonzept (gemeinsame Konfiguration, BLE, 8-s-Taste, Zeitlimits). R24 als spätere Erweiterung zurückgestellt, nicht verworfen und kein aktuelles Abnahmekriterium.
- Anforderungen, Architektur, Entscheidungen, Protokoll, Sicherheit, GPIO, Roadmap, TODO, Testplan und Konzept angepasst. Detailentwurf und Validierung offen; kein Code, keine Tests, keine Hardwareänderung.

## Anforderungsänderung R21 – 07.12.2026

- Nutzeranforderung: ein Kinderclient kann wahlweise einen oder zwei Elternclients gleichzeitig zur Überwachung bedienen. R15 bleibt bestehen.
- D08 (ein aktiver Zuschauer je Kamera) als Zielarchitektur verworfen; gemeinsamer Encoder und unabhängige autorisierte Sitzungen als Vorschlag dokumentiert.
- Architektur, Protokoll, Sicherheit, Testplan, offene Aufgaben und Roadmap angepasst. Kein Quellcode, keine Hardwareänderung, keine Tests ausgeführt; R21-Implementierung und Abnahme offen.

## Android 0.1.0-alpha.2 (Entwicklungsstand, 06.12.2026)

- PR #24 gemergt; mDNS-Härtung für unvollständige Auflösung und Routenwechsel, getrennte Sitzungsdiagnose (Versuche/Abbrüche/Kategorie/Close-Code), vier weitere JVM-Tests. Versionscode 2 für signierte Labor-Testbasis, Obtainium-Anleitung und Geräteprüfplan ergänzt. Bestehender manueller Release-Workflow, Signatur und App-ID bleiben; keine Veröffentlichung oder Gerätefreigabe.

## 0.2.1-dev – D8c.2, 06.12.2026

- Gemeinsamer expliziter IPC-v5-Komponentenlabormodus, reservierter H.264-Token, dynamischer Start, reale Fortschrittszeiten und geregeltes Cleanup. Zehn Integrationstests, CI-Nachweis im PR #34. Opus noch nicht implementiert, Zielhardwareprüfung offen, keine Betriebsfreigabe.

## 0.2.1-dev – D8c.1, 06.12.2026

- IPC-v5-Schema, Statushistorie, Core-Entscheidung und generationsgebundene Encoderfreigaben mit OFF-Abgleich; expliziter Socket-Dispatch, v1–v4 unverändert. Laufzeitadapter D8c.2 offen. CI-Nachweis im PR #34, keine Betriebsfreigabe.

## 0.2.1-dev – D8b.3, 06.12.2026

- Getrennte Kamera-/Motion-/H.264-Lebenszyklen im isolierten Laborbaustein, selektive Recovery und konservative Sperre bei unsicherer nativer Freigabe. Neun neue Softwaretests, CI-Nachweis im PR #34. Keine Änderung der bestehenden IPC-v4-Laufzeit oder Produktfreigabe.

## 0.2.1-dev – D8b.2, 06.12.2026

- Getrennte ALSA-/VOX-Worker mit eigener Fortschrittsüberwachung, begrenzter PCM-Queue und selektiver Recovery im isolierten Laborbaustein. 11 neue Softwaretestfälle; CI-Ergebnis im PR #34. Keine Änderung der IPC-v4-Laufzeit oder Produktfreigabe.

## 0.2.1-dev – D8a bestanden / D8b.1, 06.12.2026

- GStreamer 1.26.2 und synthetischer Opus-Rundlauf auf Zielhardware bestätigt; PR #33 gemergt, PR #34 Entwurf.
- Isolierte Fortschrittsmonitore und begrenzte generationsgebundene PCM-Übergabe; CI 47691912893 mit 257/257 je Python-Version, 18 neue Fälle. Noch nicht in die Laufzeit integriert, keine Betriebsfreigabe.

## 0.2.1-dev – D8a Entwurf, 06.12.2026

- Feinere Medienfehlerisolation und Opus-Arbeitspakete entworfen, synthetischer GStreamer-Preflight bereitgestellt. Zielhardwareprüfung offen; keine Runtime-/IPC-Änderung oder Betriebsfreigabe.

## 0.2.1-dev – D7-Nachtrag, 06.12.2026

- SSH-Sitzung kurz nach Teststart beendet (Nutzerangabe), plausibler Runner-Verlust; kein OOM-Kill gemeldet. Nachgereichtes get_throttled=0x0 im selben Boot. Technischer D7-Dauerlauf abgeschlossen, formaler Runner-Test nicht vollständig bestanden. D8 separat, keine Betriebsfreigabe.

## 0.2.1-dev – D7b-Rohlogauswertung, 06.12.2026

- Zwei Stunden lokaler Medienbetrieb unter natürlicher Haushaltslast ohne Recovery/Xrun; 40 Encoderzyklen, 159748 Frames, ca. 88 % Last, vollständiges finales Worker-Cleanup. Ein Clipping-Sample, Runner-Abschluss/Throttling nach Start fehlen; formaler D7-Abschluss offen. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – D6g bestanden, 06.12.2026

- Zehn neue Recovery-/IPC-Randfalltests; CI 47663706659 bestanden (239/239 je Python 3.11/3.13, Ruff). Testaufbaukorrektur ohne Laufzeitcodeänderung.
- D6 im lokalen Laborumfang abgeschlossen, D7 folgt. Keine vollständige Produktfreigabe oder Deployment.

## 0.2.1-dev – D6b–f bestanden, 06.12.2026

- 7/7 Hardware-Teiltests, 99/99 Prüfungen; D6a–f zusammen 111/111. Totalausfall, Budgetreset und -erschöpfung, IPC-Verlust während Recovery, später Core-Start, Media-Neustart/Reconnect und Versionsablehnung bestätigt. Keine ungeplanten XRuns, vollständiges Cleanup. D6g softwarebasiert offen, anschließend D7. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – D6a bestanden, 06.12.2026

- Runner r2 auf Zielhardware bestätigt, 12/12 Prüfungen: Audio-EOF aus Standby, Rückfallvideo nach 413 ms, Audio-Recovery nach 3,130 s, unveränderte Videogeneration/IPC, normaler Nachlauf und vollständiges Cleanup. D6b–g offen. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – D6-Erstversuch, 06.12.2026

- D6a vor Audiofehlerinjektion wegen Identitätsprüfung des Testskripts abgebrochen; sauberer Medienabschluss, kein Xrun/Recovery. Externer Runner r2 korrigiert und lokal selbstgetestet, Hardware-Wiederholung offen. Nur Dokumentation.

## 0.2.1-dev – D5 vorläufig beendet, 06.12.2026

- Nutzerentscheidung: keine weiteren D5-Tests in dieser Phase, technische Encoderprüfung ausreichend für die Weiterentwicklung; Ereignistrennung und Empfindlichkeitsnachweis zurückgestellt, nicht vollständig abgenommen.
- Motion-Parameter und lokale VOX-Schwelle -55 dBFS unverändert. D6 folgt. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – D5-Teilprüfung, 06.12.2026

- Sechs Ereignis-/Encoderlasttests ohne Xrun/Recovery, 10556 Frames, D5a und technische Dauerlast D5g bestätigt; Ereignistrennung D5b/c/d/e noch offen.
- Nutzerentscheidung: lokale VOX-Empfindlichkeit -55 dBFS beibehalten; -57-Vergleich entfällt, D5f nicht durchgeführt. Spätere bedarfsabhängige Kalibrierung. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – D4.3, 05.12.2026

- Nutzerfreigabe: dynamische initiale Startkoordination nun Standard im Recovery-Modus IPC v4, mit und ohne Diagnose. 4 s Timeout, 80 ms ALSA, bisherige Recovery und Freigaben unverändert.
- Vergleichsvarianten erhalten, Audio-Injektionsvalidierung auf impliziten dynamischen Start erweitert. Software-CI 47560755541 bestanden (229/229 je Python-Version, Ruff); Hardware-Regression bestanden: fünf Starts ohne Diagnose mit motion_healthy, Median 5,188 s bis beide MONITORING, kein Xrun/Recovery, Cleanup laut Skript bestätigt. D4b-Stressbefund bleibt dokumentiert, D5 folgt. Keine Betriebsfreigabe.

## 0.2.1-dev – D4b.2, 05.12.2026

- Fünf erfolgreiche Timeout-Fallbacks bei 4 s und verlängertem 5-s-Analyse-Warmup, kein Xrun/Recovery, vollständiges Cleanup. Beide MONITORING Median 6,089 s.
- Dynamische Startkoordination mit 4 s/80 ms als Recovery-Standard empfohlen, noch nicht umgestellt. D4b-Stressbefund und D5–D8 bleiben offen. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – D4b/D4c-Fallbacktests, 05.12.2026

- D4b: 5/5 korrekte Timeout-Freigaben bei 1 s, ein ALSA-Overrun mit erfolgreicher Audio-Recovery; Gesamtprüfung teilweise bestanden.
- D4c: 5/5 korrekte Startfehler-Fallbacks mit unabhängiger Video-Recovery, kein Audiofehler. Alle zehn Läufe vollständiges Cleanup, keine Throttling-Flags.
- Ergänzender 4-s-Timeout-Test vorgeschlagen; Standardwechsel offen. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – D4a-Startvergleich, 05.12.2026

- Regulärer Hardwarevergleich 20 dynamisch/20 video-first: kein Xrun/Recovery, vollständiges Cleanup. Dynamisch 20/20 motion_healthy, Median Gesamtstart 5,210 statt 6,066 s (-14,1 %), Audioempfang max. 28,90 ms.
- Software-CI 47520517224 bestanden, 225 Tests je Python 3.11/3.13. Fallback-Hardwaretests und Standardwechsel offen. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – D4a, 05.12.2026

- Dynamische Startkoordination als explizite Diagnose-/Recovery-Laborvariante, eigener Audio-Starttimeout und Fallback bei Videofehler.
- Serienrunner, Diagnose-CSV und deterministische Softwaretests ergänzt. Standard parallel/80 ms bleibt bis zum Hardwarevergleich unverändert; IPC und Recovery unverändert. Tests noch nicht bestätigt, keine Betriebsfreigabe.

## 0.2.1-dev – D4-Startbestätigung, 05.12.2026

- 40 weitere AV-Starts ohne Xrun/Recovery, vollständige Hardwarebereinigung und 80 Throttling-Messungen 0x0. Video-first 80 ms bestätigt: Audioempfang max. 25,54 ms statt 145,21 ms bei parallel.
- Dynamische Startkoordination vorgeschlagen, D5–D8 offen. Nur Dokumentation, keine Standardänderung oder Betriebsfreigabe.

## 0.2.1-dev – Startlastvergleich D1–D3, 05.12.2026

- 25 AV-Starts, ein Xrun bei parallel 80 ms; fünf isolierte Audioaufnahmen ohne Fehler. Video-first 80 ms mit maximal 23,61 ms Audioempfangsabstand als D4-Kandidat. D2a-Rohlogs zeigen Xrun vor Kamera-/Encoderstart und erfolgreiche Recovery. D4 und weitere Validierung offen. Nur Dokumentation.

## 0.2.1-dev – Erste Startlastmessung, 05.12.2026

- D0: drei ALSA-Puffergrößen exakt ausgehandelt. D2a: 1/5 parallele Starts mit Xrun, 5/5 bestätigtes Cleanup; Ressourcenstichproben unauffällig. Weitere Vergleichsläufe und Rohlogprüfung offen. Nur Dokumentation, keine Standardänderung.

## 0.2.1-dev – Medien-Diagnose, 05.12.2026

- Optionale generationsbezogene Fortschritts-, PTS-, Clipping- und Ressourcenmessung, getrennte Start-/ALSA-Puffervergleichsoptionen, Wiederholungsrunner und CSV-Zusammenfassung.
- D0–D8 Abschlussplan der lokalen Medienpfade. CI 47513105873: je 209/209 Tests Python 3.11/3.13 (18 zusätzliche Tests), Ruff und 66 formatierte Dateien bestanden. Standardstart, 80-ms-Puffer, IPC und Health-Grenzen unverändert; Hardwaremessungen offen, keine Betriebsfreigabe.

## 0.2.1-dev – Recovery-Ergänzung B, 05.12.2026

- Video-Recovery aus ACTIVE: OFF nach 462 ms, neue Generation HEALTHY nach 3,518 s, H.264 ACTIVE nach 3,882 s. Audio und IPC erhalten, vier neue Sound-Aktivierungen während Ausfall/Recovery, reguläre Rückkehr zu IDLE.
- Lokale Recovery-Kernprüfungen abgeschlossen. Startup-Xrun-Diagnose, weitere Randfälle und vollständige Abnahme offen. Nur Dokumentation; keine Betriebsfreigabe.

## Relay GHCR – 05.12.2026 (Entwicklungsstand)

- Nativer AMD64-Build und Regressionstests; exakt getestetes Image als Artefakt übertragen, im Verify-Job prüfen und ohne Neubau veröffentlichen. ARM64-Serverbuild und Multiarch-Index entfallen auf Nutzerwunsch; Kinderclient unverändert. Manuelle Freigabe auf main, standardmäßig Testlauf. Kein Deployment oder Produktivrelease.

## 0.2.1-dev – Recovery-Hardwareteilprüfung, 04.12.2026

- Echter Startup-Xrun und gezielter Audio-EOF automatisch behoben; Audio gen 1→2→3, Videoencoder unverändert, gesunde Analyse 4,185 s ab SIGTERM.
- Video-Recovery aus Standby bestanden, frische Analyse nach 3,604 s, H.264 ACTIVE nach 3,912 s; Audio und IPC erhalten. Recovery-Hold und Ereignisbetrieb erprobt.
- Ergänzung aus ACTIVE und Start-Xrun-Diagnose offen. PR #29 in IPC-v3-Branch gemergt, Integration nach main erforderlich. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – Unabhängige Medien-Recovery, 04.12.2026

- --lab-recovery (lokales IPC v4): unabhängige Mediengenerationen, fünf begrenzte Wiederanlaufversuche, Cleanup-Barriere, frische Freigaben und Recovery-Hold. Gesunder Pfad bleibt während Teilausfall verfügbar.
- V1–v3 und lokaler Resilience-Modus getrennt erhalten; gemeinsame Worker um Cleanup-Nachweise ergänzt. CI 47345077195: je 191/191 Tests Python 3.11/3.13, 26 neue Tests, Ruff und 63 formatierte Dateien. Hardwaretest offen, siehe CHILD_RECOVERY.md; keine Netzübertragung oder Freigabe.

## 0.2.1-dev – IPC-v3-Ergänzungstest, 04.12.2026

- Videoausfall aus ACTIVE: DEGRADED im Core nach 23 ms, Encoder OFF nach 459 ms, 3000 weitere Audioblöcke und drei neue Geräuschaktivierungen auch im Core. Keine weiteren Xruns, Clipping 0.
- Lokale IPC-v3-Kernprüfungen bestanden; zusätzliche Hardwarefälle und vollständige Abnahme offen. Nächste Phase unabhängige Medien-Recovery. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – IPC-v3-Wiederholung Test 2, 04.12.2026

- Isolierter Videoausfall aus OFF: Audiofreigabe nach 206 ms, 3000 weitere Audioblöcke, IPC bleibt verbunden. Kein erneuter ALSA-Overrun; einzelner Clipping-Zähler beim Start.
- Ergänzungstest mit aktivem H.264 vor Injektion und neuer VOX-Aktivierung danach offen. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – IPC-v3-Hardwareteilprüfung, 04.12.2026

- Test 1: normaler Nachlauf, Audio-EOF mit 1906 weiteren Frames im selben Encoderzyklus, IPC-Disconnect/OFF und Reconnect mit neuem Zyklus bestätigt. Exakte Signalzeiten fehlen.
- Test 2: unerwarteter ALSA-Overrun beim Start, Audio-Startfehler und Totalausfall korrekt behandelt. Isolierter Videoausfalltest zu wiederholen; Ursache des Xruns offen. Nur Dokumentation, keine Codeänderung oder Betriebsfreigabe.

## 0.2.1-dev – IPC v3, 04.12.2026

- Explizite IPC-v3-Labormodi, getrennte Medienstatus und Freigaben, Core-Rückfallentscheidung, Pfadfrische, 3-s-Lease und Video-OFF-Abgleich je Verbindung.
- CI 47337072221: je 165/165 Tests unter Python 3.11/3.13, 35 neue Tests mit u.a. echten Unix-Sockets und simulierten Quellen; Ruff-Lint und Formatierung von 56 Dateien bestanden. Zielhardwareprüfung offen. Alte Modi unverändert, kein Opus/Netz/READY, keine Freigabe. Details docs/CHILD_IPC_V3.md.

## 0.2.1-dev – Integrationsmeilenstein, 04.12.2026 (Entwurf)

- Kinderclient bis R20-Stufe 1 und aktueller Android-/Simulator-/Relay-Stand zusammengeführt. B/D mit -55 dBFS vom Nutzer bestätigt. Software-CI des zusammengeführten Stands noch offen; keine Betriebsfreigabe.

## 0.2.1-dev – Fehlerdomänen-Wiederholung B/D, 04.12.2026

- B: Audio-EOF im Standby, DEGRADED nach 21 ms, erstes protokolliertes H.264-Frame nach 225 ms ab Fehlerlog, 2093 Frames, Exit 1. D: reguläres Nachlaufende, Encoder OFF nach weiteren 507 ms, >50 s Standby, Exit 0.
- Lokale R20-Kurztests A–D bestanden; C kontrollierte Fehlerinjektion. Vorläufige VOX-Kalibrierung, IPC v3, Recovery, Opus und vollständige Abnahme offen. Nur Dokumentation; kein Merge oder Freigabe.

## 0.2.1-dev – VOX-Kalibrierung -55 dBFS, 04.12.2026

- Nutzerziel R09/R10 präzisiert: normales Atmen und leichtes Bettdeckenrascheln ohne akustische Auslösung. 150-s-Kurztest: 0 Aktivierungen in Ruhe/Rascheln, 12 in normaler Sprachphase, keine in leiser Sprachphase. -55 als lokaler B/D-Testwert, -57 als späterer Vergleich vorgeschlagen.
- Nur Dokumentation; Code/Default unverändert, weitere Kalibrierung und Abnahme offen.

## 0.2.1-dev – Fehlerdomänen-Hardwaretests und VOX-Kalibrierbedarf, 04.12.2026

- A: Audioausfall, 1279 weitere H.264-Frames im selben Zyklus; C: injizierter Videoausfall, 1999 weitere Audioblöcke. Beide Fehlerisolationstests bestanden.
- D ohne Medienfehler, Nachlaufende nicht erreicht; B wegen zu empfindlicher Geräuscherkennung nicht durchführbar. Kalibrierung mit -55 dBFS, ggf. -50 vorgeschlagen; bestehende YAML-Konfiguration, keine Default-/Codeänderung. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – Getrennte Medienfehlerdomänen, Stufe 1

- --lab-resilience: getrennte Video-/Audio-Gesundheit und Steuerthreads, lokale DEGRADED-Rückfallentscheidung, unabhängiger Cleanup, Video-Fehlerinjektion für Labortest. H.264/PCM werden verworfen. Keine Änderung an IPC v1/v2.
- CI 47326439216 erfolgreich: je 130/130 Tests Python 3.11/3.13, 16 neue Tests, 52 formatierte Dateien, Lint bestanden. Hardwareprüfung offen. Recovery, IPC v3, Opus und feinere Fehlerdomänen folgen; keine Betriebsfreigabe.

## 0.2.1-dev – Fehlertoleranter Medienbetrieb, 04.12.2026 (Entwurf)

- R20 auf Nutzerwunsch ergänzt: gesunden Medienpfad bei isoliertem Ausfall erhalten, Teilausfall melden.
- Getrennte Fehlerdomänen, DEGRADED, kontinuierlicher Rückfallstream und IPC v3 vorgeschlagen; vor Opus/WebRTC umsetzen und testen. Nur Dokumentation; bisheriges AV-v2-Verhalten unverändert, keine Freigabe.

## 0.2.1-dev – AV-Audio-Ausfalltest, 04.12.2026

- Gezielter SIGTERM an arecord erfolgreich: FAILED nach ca. 46 ms, Core UNKNOWN nach 100 ms, Encoder OFF nach 487 ms, Kamera geschlossen nach 940 ms relativ zur Zeitreferenz vor kill. Media Exit 1; Core manuell beendet (130). T17-Teilprüfung bestanden, weitere Fehlerarten/Elternclientalarm offen.
- Doppelten Cleanup-Traceback als Diagnoseverbesserung vorgemerkt. Nur Dokumentation; kein Merge oder Freigabe.

## 0.2.1-dev – AV-Hardware-Kurztest, 04.12.2026

- Gemeinsamer 300-s-Test: 15020 Audioblöcke, 6991 Videoframes in zwei Zyklen, max. Kamera-/Audioabstand 136,3/71,5 ms, Clipping 0, Media Exit 0. Gemeinsame Ereignissteuerung und Nachlauf in beobachteten Funktionen bestätigt.
- Motion-only-Start aus OFF im AV-Modus und Audio-Ausfalltest offen (Bash-Syntaxfehler im Ausfallversuch, kein Signal gesendet). Nur Dokumentation; keine Freigabe.

## 0.2.1-dev – Gemeinsame AV-Laborintegration, 04.12.2026

- AudioWorker, gemeinsame MediaHealth, explizite --lab-av-Modi und IPC v2 mit Geräusch-/Audiozuständen; gemeinsame ODER-Entscheidung und Nachlauf.
- Optionaler YAML-Abschnitt sound_detection mit -60 dBFS Laborstandard. Kein Downgrade; Kamera-Labormodus v1 bleibt erhalten.
- CI 47320049694: je 114/114 Tests unter Python 3.11/3.13, 47 Dateien korrekt formatiert, Lint bestanden. Hardwaretest offen, kein Opus/Netzbetrieb, keine Aufzeichnung, keine Freigabe. Details: docs/CHILD_AV.md.

## 0.2.1-dev – VOX-V2-Hardware-Kurztest, 04.12.2026

- V2 bei -60 dBFS: 2998 Blöcke, 2898 gültig, 982 aktiv, 5 Aktivierungen, max. Abstand 66,7 ms in Startphase, Exit 0; protokollierte Auslöseschwelle nach Einschwingen konstant -60 dBFS.
- Grundfunktion und Hintergrundstabilität im Kurztest bestanden; längere Kalibrierung und Ausfall-/Integrationstests offen. Nur Dokumentation; kein Merge oder Freigabe.

## 0.2.1-dev – VOX-Kalibrierung und Hintergrundmodell V2, 04.12.2026

- -60-dBFS-Hardwaretest: 19 Aktivierungen, 352 aktive Blöcke, max. Abstand 20,3 ms, Exit 0; unerwünschte Hintergrunddrift beobachtet.
- V2: Warmup-Median, Aufwärtslernen max. 0,5 dB/s und zweisekündige Lernpause nach Ereignis/Schwellenüberschreitung, fünf neue Regressionstests. CI 47317031633 vollständig erfolgreich (je 96/96 Tests, Ruff); V2-Hardwaretest offen, keine Freigabe.

## 0.2.1-dev – Audioaufnahme-Kurztest, 04.12.2026

- ALSA 960/3840 Frames und 60-s-Aufnahme bestanden: 3000 Blöcke, 2900 gültig, max. Abstand 20,2 ms, keine gemeldeten Aufnahmefehler, Exit 0.
- VOX bei -35 dBFS ohne Auslösung; nächster Kalibrierlauf mit -60 dBFS vorgeschlagen, kein neuer Standard. Nur Dokumentation; keine Freigabe.

## 0.2.1-dev – ALSA-Formatprüfung, 04.12.2026

- Overlay adau7002-simple auf Pi Zero 2 W aktiv; 2-s-Hardwareaufnahme S32_LE Stereo/48 kHz nach /dev/null erfolgreich, Exit 0. msbits=20 als Treiberangabe dokumentiert; akustischer Funktionstest und 20-ms-Periodenprüfung offen.
- Nur Dokumentation; keine Betriebsfreigabe.

## 0.2.1-dev – Audio-Laborstufe 1

Audio-Laborstufe 1 (03.12.2026): PCM-Aufnahme, adaptive Geräuscherkennung und Fortschrittsprüfung implementiert; CI 47046083093 je 91/91 Tests unter Python 3.11/3.13, 45 Dateien korrekt formatiert; Hardwaretest offen. Keine Änderung der bestehenden IPC-/Kameralogik, keine Aufzeichnung oder Übertragung. Details: docs/CHILD_AUDIO.md.

## 0.2.1-dev – IPC-Hardware-Kurztest, 03.12.2026

- Beobachtete Zwei-Prozess-Funktionen erfolgreich: 4 Encoderzyklen, 2003 Frames, 2 IPC-Verluste mit OFF nach 500/483 ms, Reconnect mit Restnachlauf, max. Analyseabschlussabstand 229,3 ms.
- Keine gemeldeten Medienfehler; Kamera geordnet geschlossen. Signalzeitpunkte/Exitcodes und Medienausfall bei laufendem Core nicht belegt; weitere Teilprüfungen offen. Nur Dokumentation, keine Betriebsfreigabe.

## 0.2.1-dev – IPC-Laborintegration, 03.12.2026

- Unix-Socket-Protokoll v1, Core-Client/StateManager, Media-Server/Bridge, explizite --lab-ipc-Modi, 3-s-Laborfreigabe mit Reconnect und kontinuierlicher lokaler Analyse implementiert.
- CI-Lauf 47034231942: Ruff-Lint/Formatierung erfolgreich, 40 Dateien korrekt formatiert, je 81/81 Tests unter Python 3.11/3.13. Zwei-Prozess-Hardwaretest offen.
- Keine Medienübertragung, kein READY, keine Dienstaktivierung, keine Betriebsfreigabe. Details: docs/CHILD_IPC.md.

## 0.2.1-dev – Quellcodebereinigung, 03.12.2026

- 13 Python-Dateien entsprechend den Ruff-Formatierungs-Diffs bereinigt; Lint und Formatprüfung unter Python 3.11/3.13 erfolgreich.
- Drei veraltete CLI-Testerwartungen korrigiert; CI-Lauf 47033027527 unter Python 3.11/3.13 vollständig erfolgreich (34/34 Dateien formatiert, jeweils 63/63 Tests). Keine Änderung der Programmlogik oder Prüfregeln; kein Merge.

## 0.2.1-dev – Ereignissteuerung Hardwaretest, 03.12.2026

- Beide lokalen Hardware-Kurztests bestanden: 0 Zyklen in Ruhe, 3 Bewegungsphasen/2 Zyklen mit Nachlaufverlängerung, 2118 H.264-Frames, max. Analyseabschlussabstand 213,0/174,5 ms, Exit 0.
- CI-Lint erfolgreich, Formatprüfung noch fehlgeschlagen; vollständiger CI-Test offen. Nur Dokumentation nachgeführt; IPC, Audio, Netzbetrieb, Dauerlauf und Freigabe offen.

## 0.2.1-dev – Ereignisgesteuertes Encoding, 03.12.2026

- Ereignislogik mit 30-s-Nachlauf, lokaler Encodercontroller, Encoderfortschritt und expliziter --lab-events-Modus implementiert; vorhandene Kamera-/Encoder-/Motion-Module unverändert.
- 27 gezielte Softwaretests bestanden (lokal, Blob-SHA-Abgleich), Hardwareintegration und vollständiger CI-Lauf offen.
- Keine Empfängersimulation, keine Netzwerkübertragung oder Medienaufzeichnung. Keine Dienstaktivierung oder Betriebsfreigabe. Details: docs/CHILD_EVENT_ENCODING.md.

## 0.2.1-dev – Medienprozess-Hardwaretest, 03.12.2026

- Lokaler 60-s-Monitoring-Kurztest bestanden: ca. 10 Hz, max. Analyseabschlussabstand 170,3 ms, zwei Bewegungsphasen, keine gemeldeten Medienfehler, Exit 0.
- Nur Dokumentation nachgeführt; Encodersteuerung im neuen Medienprozess, gezielte Fehlerprüfungen, Audio, IPC, Watchdog und vollständige Abnahme offen. Kein Release.

## 0.2.1-dev – Lokaler Medienprozess, 02.12.2026

- O07/O11/O13 teilweise: YAML-Validierung, MediaHealth, AnalysisWorker und expliziter Labormonitor implementiert. Bestehende Kamera-/Encoder-/Motion-Module unverändert.
- 22 gezielte Softwaretests bestanden (lokal, Blob-SHA-Abgleich); Zielhardwaretest und vollständiger CI-Lauf offen.
- Kein Encoderstart im Labormonitor, kein READY, keine Netzwerkübertragung oder Dienstaktivierung. Details: docs/CHILD_MEDIA_RUNTIME.md.

## 0.2.1-dev – Detach-Integrationstest, 02.12.2026

- Picamera2 0.3.39 per Paketmetadaten bestätigt; integrierter Detach-Kurztest bestanden: 3 Zyklen, 751 H.264-Frames bei 25 FPS, 663 gültige Analysen nach Warmup, keine Lücke >350 ms.
- Nur Dokumentation nachgeführt; Medienprozess, Gesundheitsüberwachung, Konfiguration und Langzeittests offen. Kein Release.

## 0.2.1-dev – Detach, 02.12.2026

- Detach-Laborversuch erfolgreich: 0 Analyselücken über 350 ms, 662 gültige Analysen nach Warmup, 752 Frames bei 25 FPS.
- Detach in VideoEncoder mit Versionsschutz, Ausgabe-Gate und Restart-Sperre bei Lebenszyklusfehlern übernommen; Paralleltest auf Modul umgestellt; neue Mock-Tests. Neue Revision nicht ausgeführt, keine Freigabe.

## 0.2.1-dev – Paralleltest und Detach-Versuch, 02.12.2026

- Paralleltest Standardstopp fehlgeschlagen: 3 Analyselücken >350 ms, 63 ungültige Proben nach Warmup; H.264 stabil.
- Optionaler Laborpfad zum Austragen des Encoders vor Codecstopp und Hardware-FD-Prüfung ergänzt. Versionsabhängig, nicht ausgeführt; Produktmodule unverändert.

## 0.2.1-dev – Encoderübergänge, 02.12.2026

- Synchroner Encoderstopp ~417 ms, Analyselücken 536–559 ms gemessen; erneute Motion-Initialisierung bestätigt.
- Separaten Parallel-Laborversuch ergänzt; Produktmodule unverändert, Ausführung offen.

## 0.2.1-dev – Motion V2, Hardware-Teiltest

- Ruhetest 0/534 gültige Proben aktiv, deutliche Bewegung erkannt, 25 FPS in allen Encoderzyklen.
- Analyselücken nach Encoderstopps auffällig; Labordiagnostik für Zeitabstände und Zustandswechsel ergänzt. Diagnose noch nicht ausgeführt. Kein Merge oder Release.

## 0.2.1-dev – Bewegungserkennung, 02.12.2026

- Kamera-/Encoder-Hardware-Kurztest erfolgreich; Ruhetest der Bewegungserkennung fehlgeschlagen (409/600 aktive Proben).
- Hintergrundmodell mit zeitlicher Bestätigung und Einschwingphase überarbeitet, Diagnostik und Regressionstests ergänzt. Revision noch nicht getestet; keine Freigabe.

## 0.2.1-dev – Kamera-Module, 01.12.2026

- Kamera, H.264-Queue-Ausgabe und adaptive Bewegungserkennung implementiert; O03/O07 teilweise bearbeitet.
- Mock-/NumPy-Tests und lokaler Hardwaretest ergänzt, noch nicht ausgeführt.
- Keine Dienstaktivierung, kein READY, keine Medienübertragung. Details: docs/CHILD_CAMERA_MODULES.md.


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

## Android Alpha 3 – Gerätebefund (10.12.2026)

- A3a lokale WebRTC-Empfängerprobe auf dem Nutzergerät erfolgreich laut Screenshot (Build eb28cf7403f7, H.264/Opus recvonly). Kein Netzwerk-/Dekodiertest. Ergebnis dokumentiert, keine Laufzeit-/Versionsänderung, A3b inzwischen implementiert (PR #44); Android/Pi- und übrige Geräteprüfungen offen.

## Android Alpha 5 – Update-Befund (10.12.2026)

- PR #45 gemergt, Alpha 5 veröffentlicht. Emulator-Update-Test vollständig bestanden (Lauf 48531913325, seed/verify/verify/faults erfolgreich); Nutzer bestätigt Erhalt der gespeicherten Laboridentität beim Update. T36-Teilprüfung bestanden; übrige Geräteprüfungen und ursprüngliche Verlustursache offen. Nur Dokumentation, keine neue App-Version oder Release.


## Kinderclient – D10c Runtime-Encoderanbindung (15.12.2026, Entwicklungsbranch)

- `RuntimeEncodedOutput` an V5EncoderSlot, EncoderSession und OpusWorker angebunden; opt-in in ComponentRuntime. Alte IPC-v5- und D10c-Labormodi bleiben unverändert. IPC-Schema v5 und Android-ALPN unverändert.
- D10b-SensorTimestamp/ClockBracket und D10c-ALSA-Ringzeit/Opus-Paketzeit weiterverwendet; ein gemeinsamer Capture-Worker mit 160-ms-Puffer, keine zweite Kamera-/Mikrofoninstanz. Ausgabe-Lease, Generationswiderruf, IDR-Grenze, begrenzte Warteschlangen und getrennte Fehlerdiagnose.
- Neue lokale Prüfsenke `--lab-ipc-v5 --lab-encoded-output` (private IPC, begrenzte Dauer, keine Aufzeichnung und kein Netzwerk), Unit-/Worker-Integrationstests. Testanleitung in docs/CHILD_WEBRTC_D10.md. Software-CI und Zielhardware separat zu bestätigen; kein Merge/Deployment/Release, kein Produkt-READY.


## Kinderclient – D10c Runtime-WebRTC (15.12.2026, Entwicklungsbranch)

- Lokaler Pi-Encoderbefund: zwei vollständige Zyklen, 1973 Video-AUs und 3875 Audiopakete an Prüfsenke, keine Gate-/PCM-Fehler; eine selektive Motion-Recovery beim Start, Gesamttest teilweise bestanden.
- RuntimeEncodedOutput an D10c-appsrc/Peer/RealRtpGate angeschlossen; Vorlauf aus bereits laufenden Encodern, keine zusätzlichen Hardwareinstanzen. PTS-Zuordnung über Ereignisgrenzen, Metadatenprüfung am RTP-Pad, Widerruf und begrenzte Kapazität.
- Neuer `--lab-runtime-webrtc`-Modus: UDP-Loopback-DTLS-SRTP und RTP-only-Zähler, keine externen Empfänger, kein Produkt-READY. Unit-Tests, Pi-Testanleitung, native Prüfung offen. IPC-Schema, PKI/ALPN und bisherige Labormodi unverändert. Keine Freigabe.

- Zweiter Runtime-WebRTC-Pi-Test: SDP-Answer scheitert an REAL_SDP_PROFILE, Prime-Gate vollständig und Cleanup sicher; lokale Encoder/Erkennung stabil. RTP-only-Empfänger explizit mit RECVONLY-Codec-Preferences aus validiertem Offer konfigurieren, keine Profil-/Sicherheitsprüfung gelockert. Ergänzte Profildiagnose und Regressionstests; native Wiederholung offen (PR #86).


- Dritter Runtime-WebRTC-Pi-Test: H.264-Aushandlung 42c028 und erster Live-RTP-Empfang über drei Generationen bestätigt (1199/139 RTP-Pakete), jedoch je drei Video-/Audio-Ausgabefehler. Kapazitätsretry im Runtime-Pump nichtblockierend je Track, unveränderte Queue-/Frischegrenzen; erweiterte Transport-/CPU-Diagnose und Regressionstest. Native Wiederholung offen.


- Vierter Runtime-WebRTC-Pi-Test: Audio ohne Ausgabefehler (6376/6376 RTP), Video weiterhin vier Ausgabe-Faults und vier PTS-Gaps. RTP-only-Loopback-Empfänger zählt über native Sink-Statistiken statt Python-Paketcallbacks; erste RTP-Latenz je neuer PTS diagnostiziert, Sicherheitsgrenzen unverändert. Native Wiederholung offen.

- Fünfter Runtime-WebRTC-Pi-Test: lokale Encoder stabil (3939/7876), Video nur 18 AUs/187 RTP, Audio 7743/7743 RTP, ein Videoausgabefehler, keine Audioausgabefehler oder PTS-Gaps, Cleanup bestätigt. Nutzerentscheidung: weitere Loopback-Testreihe beenden und Android-Laborempfänger anbinden. Umsetzungsreihenfolge dokumentiert; keine Laufzeit-/APK-Änderung.


## Kinderclient – D10c authentifizierter Android-Runtime-Vergleich (15.12.2026, Entwicklungsbranch)

- Neuer einmaliger Runner `scripts/test_android_runtime.sh` (15/60 s) mit bestehender Labor-PKI, TLS 1.3, ALPN /3 und Alpha-28-Empfänger. Nach Authentifizierung ComponentRuntime und separaten IPC-v5-Core im begrenzten kontinuierlichen Labormodus starten. Kein zusätzlicher Hardwarebesitzer oder Loopback-Empfänger.
- Prime aus vorhandenem Encoder, READY vor Live, Runtime-RTP an konkrete IPC-Epoch/Generation und 5-s-Alive-Lease gebunden. DONE nach bestätigtem Transport-/Core-/Hardware-/IPC-Cleanup. Neue Tests und redigierte Transport-/Prozessdiagnose. Keine neue APK/PKI/Wire-Version, kein Merge/Deployment/Release. Native Zielprüfung und Produkt-Sitzungssteuerung/Ereignismodus/R20/R21 offen.

- Android-Runtime-Hardwarevergleich 15/60 s: Authentifizierung, READY, echte H264-/Opus-Übertragung und Cleanup bestätigt; beide Tests nach ca. 1,3 s Livebetrieb mit runtime_appsrc_full im Video abgebrochen, Audio-Output-Faults 0. Android VIDEO_FRAME_STALE, nachfolgende ConnectException beim erwarteten Retry gegen Einmalserver. Loopback als notwendige Fehlerursache ausgeschlossen, genaue Senderursache offen; gezielte Stufendiagnose vorgeschlagen, keine Laufzeitänderung.

- D10c Android-Runtime: Schritt 1 unabhängige Video-/Audio-appsrc-Worker statt Medienpump im TLS-Loop. Unveränderte Queue-/Frische-/Retry-/IPC-/RTP-Grenzen; 5-ms-Poll je Track, sichere Join-Reihenfolge vor Peer-NULL, Fehler-/Laufzeitdiagnose. Tests mit realen Threads und Doubles, native Hardwareprüfung offen. Producer-Weckung folgt separat.

- Android-Runtime-Hardwaretest Schritt 1: unabhängige Worker und Join/Cleanup bestätigt, max Schleifenabstand 36,5/20,3 ms; Video-Retry-Altersfrist weiterhin überschritten (17 AUs/184 RTP, 77 Audio-RTP, Runner Exit 1). Schritt 1 funktional bestanden, kontinuierlicher Videodurchsatz offen. Befund dokumentiert; keine Laufzeitänderung.

- D10c Android-Runtime: Schritt 2 ereignisgesteuerte Producer-Weckung getrennter Transportworker bei leer->nicht leer (Condition unter Queue-Lock); 100-ms-Leerlauf-Fallback, unveränderter 5-ms-Kapazitätsretry, Stop/Sessionende weckt beide. Neue Warte-/Retrydiagnose und Thread-Regressionen, keine Änderung der Sicherheits-/Queue-/Zeitstempelgrenzen. Native Android-Prüfung offen.

- Android-Runtime-Hardwaretest Schritt 2: Producer-Weckung und sicherer Join bestätigt (idle_data_ready 5/15); Video weiterhin runtime_appsrc_full nach ca. 0,49 s (6 AUs/60 RTP/2 dekodierte Frames), Audio 20 RTP ohne Output-Fault. Runner Exit 1, Core Exit 0. Stufendiagnose und RTP-/IPC-Autorisierungsprofilierung als nächster Schritt vorgeschlagen, keine Laufzeitänderung.

- D10c Android-Runtime: Schritt 5a --profile-transport mit begrenzter PTS-Stufenkorrelation bis webrtcbin-Sink, RTP-Callback-Wand-/Thread-CPU-Zeit, Gate-/Runtime-/IPC-Prüf- und Lock-Zeiten. Abschlussdiagnose CPU/RSS/Temperatur auch bei kurzem Livebetrieb. Keine Sicherheits-/Puffer-/Profiländerung; native Prüfung und gezielte Optimierung offen.

- D10c Android-Runtime Schritt 5a Hardwareprofil: Video weiterhin runtime_appsrc_full, appsrc-Wartezeit max 420,9 ms, Parser bis erster RTP-Guard nur wenige ms, Lock-Wartezeiten max 58,8 us, Live-Prozess-CPU 175,4 %. 29 Video-RTP ohne vollständige Android-Frames, 45 Audio-RTP. Referenzvergleich und vollständiger RTP-AU-/downstream-Fortschritt als nächste Untersuchung; keine Laufzeitänderung. Python CI 49660261585 erfolgreich.

- D10c-Referenzvergleich 16.12.2026: eigenständiger Sender 15-s-Profil erfolgreich (408 Video-AUs, 809 Opus-Pakete, Android 24,9 FPS/47975 Samples/s, STOP/DONE, Exit 0). Drei profilierte Runtime-Wiederholungen weiterhin fehlgeschlagen (ein PCM-Überlauf vor READY, zwei Video-appsrc-Rückstaus; einmal zusätzlich Audio-Stale). Runtime-Regression stark gestützt, Einzelursache offen; nur Dokumentation.

- D10c: weitere 2x15-s- und 1x60-s-Referenzläufe erfolgreich. Explizites Android-Runtime-Motion-Isolationslabor --lab-no-motion: kein MotionWorker/Detektor/Luma-Kopie, echter UNAVAILABLE-Status, Core bleibt DEGRADED; begrenzter Sonderabschluss bei sonst gesunden aktiven Pfaden. Default, VOX, Autorisierung, Medienparameter und Wire unverändert. Native A/B-Prüfung offen.

- D10c Motion-Isolation: Python CI 49806283269 erfolgreich (3.11/3.13, 628 Tests in 3.11). Hardware 0/3 der profilierten 15-s-Läufe erfolgreich, Video-appsrc-Rückstau trotz geringerer Prozess-CPU unverändert; erste Live-AU erreicht webrtcbin nur teilweise nachweisbar, Android keine vollständigen Frames. Ergebnisse dokumentiert, 60-s-Lauf entfällt, Kontrolllauf ohne Profilierung empfohlen. Keine Laufzeitänderung.

- D10c Motion-Isolation ohne Profilierung: 0/3 Kurztests bestanden, je fünf Video-AUs und 56/61/60 empfangene RTP-Pakete ohne vollständige Frames; Rückstau unverändert. Separate begrenzte Fragment-/Marker-Diagnose als nächster Schritt vorgeschlagen, nur Dokumentation.

- D10c: optionale gemeinsame RTP-Fragmentdiagnose --trace-fragments in beiden Android-Laborsendern. Vorlauf plus erste acht Live-Video-AUs, Größe/NAL/relative Zeitbasis, Paket-/Gruppen-/Marker-/Sequenzsprungstatistik am Gate und webrtcbin-Eingang, Push-Bestätigung und Fehlerzeitpunkt. Keine Nutzdatenaufzeichnung oder Sicherheits-/Medienparameteränderung. Native Prüfung offen.

- D10c: nativer RTP-Fragmentvergleich Referenz erfolgreich, Runtime fehlgeschlagen; erste Live-IDR im Runtime-Gate 34/46 RTP freigegeben, 12 einschließlich Endmarker nach appsrc-Fehler verworfen. Auch Vorlauf bei identischer Paketanzahl 3,73x langsamer. Diagnose validiert, Ursache der langsamen Verarbeitung offen. Nur Dokumentation.

- D10c Android-Runtime: --lab-no-vox für explizite VOX-Isolation ohne VOX-Worker/Detektor/PCM-Verbraucher. ALSA/AudioHealth/Opus und Medienfreigaben unverändert, ehrlicher UNAVAILABLE-Status, Core-Laborabschluss für exakt erwartete Analysezustände. Fragmentvergleich auf Hardware offen.

- D10c VOX-Isolation Hardwarebefund: Analyse korrekt deaktiviert, beide Medienquellen/Encoder aktiv, Runtime weiterhin runtime_appsrc_full. Erste IDR 46 RTP, 37 freigegeben, 9 einschließlich Marker verworfen; Prime-Fragmentabstand praktisch unverändert. Keine wesentliche Durchsatzverbesserung nachgewiesen; nächste Callback-/Thread-Zeitdiagnose vorgeschlagen. Nur Dokumentation.

- D10c Android-Runtime: optionaler --lab-reference-start mit kurzlebigen Referenzproben, Runtime-Kamera/Core erst nach READY und Mikrofon erst nach erstem bestätigten Video-appsrc-Push. Gestufte einmalige Grant-Bindung, keine Frist-/Queue-/Wire-/Medienparameteränderung. Native Startup-/Fragmentprüfung offen.

- D10c Referenzstart Hardwarebefund: Vorlaufdauer bei gleicher Paketanzahl -74,9 %, neue Startfolge/gestufte Grants bestätigt, erste acht Live-AUs vollständig am Sink markiert und Android dekodiert wieder Frames. Runtime dennoch nach 17 Video-AUs mit appsrc-Retry-Altersfehler abgebrochen. Späterer Engpass offen; nur Dokumentation.

- D10c: --trace-fragments in beiden Sendern erweitert auf 32 Live-Video-AUs plus Prime, gemeinsame monotone Audio-/IPC-/RTP-Zeitmarken, Prozess-CPU-Phasen und AU-bezogene Kapazitätsblockade/-fehler. Keine Änderung der Medien-/Sicherheitsparameter oder Startfolge. Native Prüfung offen.
