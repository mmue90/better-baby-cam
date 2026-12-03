# Kinderclient – Ereignisgesteuertes Encoding, 03.12.2026

Status: implementiert; 27 gezielte Softwaretests bestanden; Zielhardwaretest dieser Integration offen. Baut auf feature/child-media-runtime auf (lokaler Monitoring-Kurztest bestanden). Kein READY, keine Betriebsfreigabe, keine Dienstaktivierung, kein Einsatz am Kind.

## Zuständigkeiten und Grenzen

- core/event_manager.py: reine Entscheidungslogik, ohne Hardwarezugriff. Zustände UNAVAILABLE (ungültige Mediengesundheit), BLOCKED (keine Freigabe), IDLE (kein Ereignis/Nachlauf abgelaufen), ACTIVE (aktuelles Ereignis), HOLD (Nachlauf). Freigabe standardmäßig false. 30 s Nachlauf ab letzter gültiger aktiver Analyse, monotone Zeit. Erneute Bewegung aktualisiert den Ereigniszeitpunkt. Keine manuelle Lease oder Geräuschintegration in dieser Revision. Später wird die Freigabe an eine tatsächlich autorisierte Empfängersitzung gebunden.
- media/stream_controller.py: Start/Stopp im Steuerthread; Consumer in eigenem Thread liest H.264-Queue und verwirft Nutzdaten unmittelbar nach Auswertung der Metadaten. Vor Stopp Consumer beenden, bewährten Detach-Stopp verwenden. Kein mehrfacher Start/Stop bei unverändertem Wunsch. Bei Hardwarefehler kein erneuter Start derselben Controllerinstanz; Fehler wird gespeichert; Prozessende erforderlich. Hardwarebereinigung kann blockieren, externer Supervisor weiterhin erforderlich.
- media/media_health.py: letzter gültiger aktiver Bewegungszeitpunkt gespeichert, auch wenn Motion inzwischen inaktiv wurde; keine Ereignisfreigabe aus fehlerhaftem Gesundheitszustand. Separater Encoderzustand OFF/STARTING/ACTIVE/STOPPING; ACTIVE erst nach tatsächlichem Frame ohne gemeldeten Fehler. Erste Ausgabe muss Keyframe laut Encoderkennzeichnung sein. Leere/ungültige Ausgabe, nichtmonotone oder >120 ms PTS-Abstände, >1 s bis erster Ausgabe bzw. zwischen empfangenen Encoderframes werden als Fehler behandelt. Diese Laborgrenzen sind vorläufig, keine Ende-zu-Ende-Latenzmessung. Kamera-/Analyseüberwachung unverändert; 350-ms-Grenze bleibt bestehen.
- media/main.py: neuer expliziter Modus --lab-events, getrennt von --lab-monitor. Nur lokale Kamera und Encoder, keine Netzwerkverbindung, keine Sitzung, keine Aufnahme; die lokale Laborfreigabe ist keine simulierte Peer-Authentifizierung. Keine neue verbindliche Architekturentscheidung. Die Ereignislogik läuft bis zur späteren IPC-Anbindung im Labormedienprozess; regulär gehört sie zum core. Konfiguration hold_seconds bereits vorhanden und wird nun verwendet, Default 30 s. manual_lease_seconds weiterhin nur eingelesen. camera.py, video_encoder.py und motion_detector.py bleiben unverändert.

## Softwaretests

27 gezielte Tests bestanden in lokaler hardwareunabhängiger Umgebung (pytest 9.0.2; 0,28 s). Git-Blob-SHA der ausgeführten Quell- und Testdateien mit Repository abgeglichen; minimale Paketmetadaten für CLI-Version. Testgruppen: EventManager 9, StreamController 5 (FakeEncoder), MediaHealth 11, CLI 2 (davon Moduswahl mit gemocktem run_monitor). Kein vollständiger CI-/Lintlauf oder Hardwaretest. Getrennte Tests können keine reale Thread-/Hardwareintegration bestätigen.

## Zielhardwareprüfung (nur ruhiger Laboraufbau ohne Kind)

Branch feature/child-event-encoding auschecken, child-client übertragen, bestehendes install.sh erneut ausführen, Konfiguration unverändert lassen. --check-config muss Exit 0 liefern. Startmeldung muss hold_seconds=30.00 zeigen (sonst Testzeiten an tatsächlichen Nachlauf anpassen).

1. Ruhige Szene, 20 s, --lab-events --duration 20. Erwartet: nach Warmup MONITORING, event=IDLE, encoder=OFF, cycles=0, motion=False, keine Fehler, Exit 0.
2. Bewegungs-/Nachlauftest, --lab-events --duration 120. Ab Beginn des Monitorings ungefähr 0–10 s Ruhe, 10–15 s Bewegung, 15–25 s Ruhe, 25–30 s Bewegung, 30–75 s Ruhe, 75–80 s Bewegung, 80–120 s Ruhe. Zeitfenster sind Richtwerte. Erwartet: erstes Encoding nach erster Bewegung; zweite Bewegung vor Ablauf verlängert Nachlauf ohne Neustart; erstes Abschalten ungefähr 60 s; drittes Ereignis löst zweiten Zyklus aus; zweites Abschalten ungefähr 110 s; bis Testende kontinuierliche Analyse. Tatsächlicher Nachlauf beginnt beim letzten gültigen aktiven Analyseergebnis, nicht beim manuell geschätzten Ende physischer Bewegung.

    set -o pipefail
    timeout --kill-after=5s 45s /opt/babycam/venv/bin/babycam-media --lab-events --duration 20 2>&1 | tee ~/babycam-events-static.log
    echo "Exit-Code: $?"

    timeout --kill-after=5s 150s /opt/babycam/venv/bin/babycam-media --lab-events --duration 120 2>&1 | tee ~/babycam-events-motion.log
    echo "Exit-Code: $?"

Erwartete Logwerte: state=MONITORING (lokale Analyse), reason=None, event=ACTIVE/HOLD/IDLE, encoder=ACTIVE/OFF, cycle=1/2, hold_remaining=..., frames ansteigend bei aktiver Ausgabe, first_frame_ms <1000 (ab Encoderstartanforderung bis Verbrauch), encoder_max_gap_ms ideal ~40, Grenzwert 120, max_gap_ms <=350 nach Einschwingen, abschließend encoder_final=OFF cycles=2 reason=None und Exit 0. Bei OFF bleiben die Statistiken des letzten Zyklus erhalten; encoder_age=None. Positivtest nur bestanden, wenn beide Zyklen und Nachlaufverlängerung tatsächlich beobachtet werden; Exit 0 allein ist kein Nachweis von Bewegung oder Encoderausgabe. Keine neue Test-ID; Teilprüfungen T07/T08/T17/T22. Keine absichtliche Kameratrennung unter Spannung.

## Offen

Zielhardwareintegration einschließlich Ressourcenmessung und wiederholter Übergänge; vollständiger CI-Lauf; tatsächliche Bildrate/Bitrate/Profil/SPS/PPS/IDR am Bitstream und Empfänger (Keyframe-Flag ist kein Bitstream-Nachweis), Ende-zu-Ende-Startlatenz, Fehler-Injektion auf Hardware, systemd/Watchdog, IPC, autorisierte Sitzungssteuerung, Audio-ODER-Ereignisse und manuelle Lease, IR, Dauerlauf. Keine Standardaufzeichnung. Ein blockierter Start-/Stoppaufruf kann weiterhin den Steuerthread blockieren; Analyseworker bleibt separat, Shell-Timeout nur Laborhilfe. Zwischen Snapshot und Steueraktion kann sich Zustand ändern; nächste Schleife prüft erneut, bei lokalem Fehler wird die Ausgabe beendet. Im späteren Netzbetrieb muss der Sendepfad unabhängig und fail-closed abgesichert sein.

## CI-Nachprüfung, 03.12.2026

PR #7: CI-Lauf 47027712164 scheiterte in Python 3.11 an drei B905-Befunden (absichtlich ungleich lange Paare in älteren Laborskripten) und einem E501-Befund im Einstiegspunkt; Formatprüfung und pytest wurden dort übersprungen, Python 3.13 abgebrochen. Die drei zip-Aufrufe verwenden nun explizit strict=False, die Bedingung im Einstiegspunkt ist umgebrochen. Keine Änderung der Ereignis-/Encoderlogik. Erneut 27 gezielte lokale Tests bestanden (0,27 s, pytest 9.0.2; Git-Blob-SHA des korrigierten Einstiegspunkts 3dca90ae13e2af73699fa5e7dfaffa18cdeb6c00 abgeglichen). Nachprüfung im CI-Lauf 47029650545 zum Codecommit d4f3d1b9907c6c9cd11c39c32fff965d34064211 zum Zeitpunkt der Dokumentation noch laufend. Vollständige CI-Freigabe weiterhin nicht bestätigt.
