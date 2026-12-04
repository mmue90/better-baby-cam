# Änderungshistorie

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
