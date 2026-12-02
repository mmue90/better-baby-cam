# Kamera-Module – Entwicklungsstand 01.12.2026

Implementiert, nicht auf Zielhardware geprüft: camera.py, video_encoder.py, motion_detector.py. Die bisherige Referenzkonfiguration inklusive RAW-Stream bleibt bestehen (siehe CHILD_LAB_RESULTS_2026-12-01.md). Kein READY, keine automatische Dienstaktivierung, keine Netzwerkübertragung. main.py bleibt Platzhalter. Keine neue verbindliche Architekturentscheidung.

## Schnittstellen

- Camera.start/close (oder Kontextmanager), capture_luma: kopierter Y-Kanal 180×320, SensorTimestamp in ns und monotone lokale Empfangszeit. Kamera und Encoder-Lebenszyklus ausschließlich im selben Steuerthread. Encoder vor Kamera stoppen. Capture kann bei Hardwarefehler blockieren; Prozessüberwachung/Timeout noch erforderlich.
- VideoEncoder.start/stop/read: RAM-Queue mit acht Einträgen, maximal 2 MiB je Eintrag. Output-Callback ohne blockierende Queue-Writes. Überlauf setzt failed; Steuerung muss Encoder stoppen, Sitzung verwerfen und neu synchronisieren. Keine stillen Drops als regulärer Betrieb. Zeitstempel relativ zum Encoderstart in µs; gemeinsame AV-Zeitbasis noch offen. Baseline explizit angefordert; SPS/PPS/IDR und Bitrate am Bitstream noch prüfen. Kein Prebuffer; keine Speicherung oder Netzwerkendpunkte.
- MotionDetector.update(pixels, now): uint8 Y-Kanal 180×320, streng steigende monotone Sekunden. Ergebnis score, active, initialized. ROI als bool-Maske. Differenz zum float32-Hintergrund mit globalem Median-Offset; bewegte Pixel nur um globalen Offset nachführen, übrige Pixel mit Lernrate 0,02. Schwellwert >18, Anteil >=0,005, Mindestdauer 0,2 s. Bei Lücke >0,35 s neu initialisieren (kein Erkennungsnachweis während Initialisierung); bei IR-Umschaltung reset() aufrufen. Globale Beleuchtungswechsel mit Clipping, großflächige Bewegung, dauerhaft veränderte Szene und Nachtsicht müssen kalibriert werden. Keine zuverlässige Erkennung von Atmung oder medizinischen Ereignissen behauptet.

## Prüfungen

Hardwareunabhängige pytest-Tests für Kamera-Mock, Bewegung und Encoder-Queue hinzugefügt; nicht ausgeführt. NumPy als Entwicklungsabhängigkeit; Pi nutzt weiterhin APT-NumPy. Hardwaretest nach Installation des Branchs:

    /opt/babycam/venv/bin/python ~/child-client/scripts/test_media_modules.py

Drei Zyklen mit 10 s Monitoring und 10 s Encoding; keine Medienaufzeichnung. Erfasst Analysezahl, aktive Bewegungsproben, Anzahl Encoderframes und maximales PTS-Intervall. Erste Ausgabe muss Keyframe sein. Kein vollständiger Leistungs-, Sicherheits- oder Akzeptanztest. Test in Laborumgebung ohne Kind. Noch offen: YAML-Anbindung, echte Mediengesundheit, IPC, Watchdog, IR-Reset-Anbindung, Audio, WebRTC, wiederholte Ressourcenmessung, Kalibrierung und Dauerlauf. T01/T07/T17/T22 bleiben offen, O03/O07 teilweise bearbeitet. Die bereits bestehenden kollidierenden Android-Test-/Entscheidungs-IDs werden hier nicht neu vergeben.

## Hardware-Teiltest 02.12.2026

Nutzer meldet erfolgreiche Installation und Importe, Laborlauf Exit 0. Drei Zyklen, jeweils 100 Analyseproben je 10-s-Phase; Encoder je 250 Frames, FPS 24,998 / 24,998 / 24,999, maximale PTS-Abstände 40059 / 40008 / 40013 µs. Initialer Keyframe und Queue-Prüfungen im Laborlauf ohne Fehler. Kamera-/Encoder-Kurztest bestanden. Motion aktiv je Phase 72/100, 100/100, 97/100, 100/100, 96/100, 100/100; insgesamt 565/600. Tatsächlicher Szenenverlauf nicht dokumentiert, Erkennungsqualität daher offen. Verdacht auf persistente Vordergrundmaske bei statischer Szenenänderung und Initialisierung vor stabiler Belichtung; kontrollierter Ruhe-/Bewegungstest erforderlich. Keine neue Ressourcenmessung oder Bitstream-Profilprüfung. Unit-Tests weiterhin nicht als ausgeführt bestätigt. T01/T07/T17/T22 und Produktfreigabe offen.
