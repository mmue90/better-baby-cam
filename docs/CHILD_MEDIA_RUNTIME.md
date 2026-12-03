# Kinderclient – Medienprozess, Entwicklungsstand 02.12.2026

Status: implementiert; 22 gezielte hardwareunabhängige Tests erfolgreich; lokaler Monitoring-Hardware-Kurztest dieser Revision bestanden; Encoderwechsel mit dem neuen Worker noch offen. Vorherige Kamera-/Encoder-Hardwaretests siehe CHILD_CAMERA_MODULES.md. Kein Einsatz am Kind, keine Betriebsfreigabe. Kein READY, keine Netzwerkverbindung, keine Aufzeichnung, keine Dienstaktivierung.

## Module und Zuständigkeiten

- common/config.py: YAML SafeLoader mit Prüfung doppelter/unbekannter Schlüssel, Dateigrößenlimit 64 KiB, typisierte unveränderliche MotionConfig/MediaConfig; vorhandene config_version 1 kompatibel. LOCAL_ONLY und Relay false; Video/Audio/IPC derzeit feste Referenzwerte, andere Werte werden abgewiesen. Motion- und Health-Parameter validiert; Nachlauf/Lease nur eingelesen, noch nicht ausgeführt. Kein automatischer Konfigurationswrite oder Reload.
- media/analysis_worker.py: Picamera2 post_callback kontrolliert Sensorzeitstempel und meldet jeden empfangenen Kameraframe an MediaHealth. 10 Hz im Mittel nach Sensorzeit, Kopie des Y-Kanals 320×180, Queue maximal zwei Einträge. Separater Worker besitzt den MotionDetector; keine blockierende Queue-Übergabe, Überlauf ist Fehler. Start/Stopp und Registrierung im Steuerthread; keine erneute Verwendung derselben Workerinstanz. Unveränderte Kamera-/Encoder-/Motion-Module.
- media/media_health.py: STARTING bis zu gültiger Analyse, MONITORING nur bei lokal gültigem Fortschritt, FAILED mit gespeichertem Fehler. Motion-Status bei ungültiger Analyse null/None. Kamera-Timeout 2 s, Sensor- und Analyseabstände nach Einschwingen sowie Empfang-bis-Analyseabschluss maximal 350 ms als Referenz, Initialisierungs-Timeout 8 s nach Kamera.start. Prüfung alle 50 ms im Steuerthread; Fehler bleiben bis Neustart gespeichert. Keine Aussage zu Audio, Netzwerk oder gesamter Systemgesundheit. Blockierende Kamera-Initialisierung/-Bereinigung muss externer Supervisor erkennen; Thread-Join-Timeout allein garantiert keine Ressourcenfreigabe.
- media/main.py: --version und --check-config ohne Kamerazugriff. Ohne expliziten Modus Exit 1. --lab-monitor startet nur Kamera und kontinuierliche Analyse, protokolliert Zustandswechsel und alle fünf Sekunden Status; SIGINT/SIGTERM fordern geordnetes Ende an. Optional --duration in Sekunden; nach Ablauf Exit 0 nur bei MONITORING, bei Fehler Exit 1, ungültige Konfiguration Exit 2. Kein Encoderstart in dieser Phase, weder manuell noch ereignisgesteuert. Encoder bleibt unabhängig getestet.

## Hardwareunabhängige Tests

22 Tests in test_config.py, test_analysis_worker.py, test_media_health.py und test_media_main.py bestanden (pytest 9.0.2, NumPy 2.3.5, PyYAML 6.0.3, lokale isolierte Testumgebung ohne Pi, minimale Paketmetadaten für CLI-Version). Alle vier Modul- und Testdateien vor Auswertung per Git-Blob-SHA mit Repository abgeglichen. Nicht der vollständige Repository-/CI-Lauf; keine Hardware, kein tatsächlicher Dienststart geprüft. Neue dev-Abhängigkeit PyYAML; Zielgerät verwendet weiterhin APT-Pakete.

## Zielhardwaretest

Branch feature/child-media-runtime lokal auschecken, child-client übertragen, install.sh erneut ausführen (bestehende /etc/babycam/config.yaml bleibt erhalten).

    /opt/babycam/venv/bin/babycam-media --check-config
    set -o pipefail
    timeout --kill-after=5s 90s /opt/babycam/venv/bin/babycam-media --lab-monitor --duration 60 2>&1 | tee ~/babycam-media-runtime.log
    echo "Exit-Code: $?"

Ruhige Laborszene zu Beginn und am Ende, dazwischen deutliche Bewegung, dann wieder Ruhe. Erwartet: STARTING mit motion=None, danach MONITORING, motion wechselt bei deutlicher Bewegung True und anschließend False, samples steigen, max_gap_ms nach Einschwingen unter 350 ms, Exit 0. Die protokollierte Maximalzeit umfasst auch Warmup; bei auffälligem Wert genaue Ursache prüfen. Kein FAILED. Test mit SIGINT bei offenem Labormonitor zusätzlich sinnvoll. Keine Kamera abziehen, solange Gerät unter Spannung steht. Keine reale Babyaufnahme. Neue lokale Tests sind Teilprüfungen zu T07/T17/T22; T01/T07/T17/T22 insgesamt offen.

## Nächste Schritte und Risiken

Kontinuierlichen Analyseworker im Encoderwechsel verifizieren; ereignisgesteuerte Steuerung im lokalen Labortest (ohne Empfänger keine reguläre Encoderaktivität), danach IPC zum core, Audio/IR-Integration, WebRTC und Authentifizierung. Watchdog und systemd fehlen, Timeout via Shell nur Laborhilfe. Kamerasensor-/Analysefehlerpfade mit Mocks prüfen; Last-/Ressourcenmessung, kleine/geringe Bewegung, Nachtsicht und Dauerlauf offen. Vor Implementierung von IR-Reset muss der erwartete Neuinitialisierungszustand explizit von einer unbeabsichtigten Lücke unterschieden werden. Keine neuen verbindlichen Entscheidungen oder Test-IDs; bestehende ID-Kollisionen bleiben offen.

## Zielhardware-Kurztest 03.12.2026

Nutzerprotokoll: babycam-media --lab-monitor --duration 60 mit äußerem 90-s-Timeout. IMX219, libcamera 0.8.0+rpt20261104, VC4, Main 1920×1080 YUV420, Lores 320×180 YUV420 und RAW. Konfiguration für diesen Aufruf erfolgreich geladen; separater --check-config-Aufruf nicht protokolliert. Kamerastart 04:15:24,751; STARTING 04:15:24,754; erster MONITORING-Zustand 04:15:27,166 (2,412 s ab STARTING, 3,791 s ab Labormeldung). Danach durchgehend MONITORING ohne gemeldeten Fehler oder Neuinitialisierung. Erste gültige Statusmeldung 21 Proben; letzte Statusmeldung 594 Proben (573 zusätzliche Proben in 57,327 s, 9,995 Hz). Maximaler protokollierter Analyseabschlussabstand 170,3 ms (inklusive Einschwingen); größte in den periodischen Statusmeldungen sichtbare Kamera-/Analysealter 38,24/106,88 ms, keine kontinuierliche Maximalwertmessung dieser Alter. Motion True 04:15:44,628 bis 04:15:55,854 (11,226 s), erneut 04:16:06,726 bis 04:16:14,426 (7,700 s). Tatsächliche Bewegungszeitpunkte nicht unabhängig gemessen, daher keine quantitative Erkennungslatenz oder Sensitivität ableitbar. Kamera gestoppt 04:16:24,849, geschlossen 04:16:25,264; Exit 0. Lokaler Monitoring-Kurztest bestanden. Keine Encoderaktivität in diesem Modus, kein Audio, kein Netzwerk, kein Fehler-Injektionstest, kein SIGINT/SIGTERM-Test, keine neue Ressourcenmessung. T07/T17/T22 bleiben insgesamt offen. Nächster Schritt: Ereignissteuerung mit 30-s-Nachlauf und explizitem lokalem Encoder-Labortest (Frames verwerfen, keinen Empfänger vortäuschen), dann IPC-Integration. Nur Dokumentation geändert; keine Betriebsfreigabe.

## Folgeentwicklung 03.12.2026

Ereignislogik, Encodercontroller und Encoderüberwachung in feature/child-event-encoding implementiert. Lokaler expliziter --lab-events-Modus mit RAM-Verwerfen; der bisherige --lab-monitor bleibt ohne Encoding. 27 gezielte Softwaretests bestanden; neue Hardwareintegration offen. Siehe [Ereignissteuerung](CHILD_EVENT_ENCODING.md).
