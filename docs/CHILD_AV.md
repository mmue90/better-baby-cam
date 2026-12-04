# Gemeinsame Kamera- und Audiointegration – Labor (04.12.2026)

Status: implementiert, vollständige Software-CI bestanden, kombinierter Hardware-Kurztest in beobachteten Funktionen bestanden; gezielter ALSA-Prozessausfalltest bestanden; weitere Teilprüfungen offen. Aufbau auf feature/child-audio (isolierte Audioaufnahme und VOX V2 getestet). Kein produktiver Dienst, keine Netzwerkverbindung, keine Aufzeichnung, kein READY, kein Opus. H.264 wird lokal encodiert und sofort verworfen, PCM kontinuierlich analysiert und verworfen.

## Architektur und Konfiguration

Expliziter --lab-av-Modus bei babycam-media und babycam-core. Kamera-Worker und AudioWorker arbeiten unabhängig; AudioWorker besitzt allein die AlsaCapture-Quelle und den SoundDetector V2. Keine PCM-Queue und keine Audiodaten über IPC. Die Kamera-/Encoder-Hardware wird weiterhin ausschließlich im Media-Steuerthread gesteuert (Lores-Callback/Analyseworker wie bisher). AudioHealth prüft Empfangsfortschritt, konstanten Kanal und Clipping; MediaHealth erhält vollständige Analyseergebnisse und monotone Zeitpunkte unter Lock. Medienzustand MONITORING erst nach Initialisierung beider Analysen. Fehlender Audiofortschritt länger als 1 s, fehlender Abschluss, unerwarteter Reset oder Audio-Worker-Fehler werden verriegelt als FAILED. Audio-Worker-Cleanup mit maximal 6 s Join (arecord-Lesetimeout 1 s und TERM/KILL jeweils bis 2 s). Keine automatische Rückkehr in kamerabasierten Betrieb. Main widerruft Lease, beendet Encoder, IPC, Audio und Kamera; unabhängiger Supervisor für blockierende Hardwareoperationen bleibt offen. Kein Anspruch auf garantierte physische Abschaltzeit.

Bestehende YAML-Version 1 und alte Modi bleiben gültig. Optionale neue Sektion, Standardwerte für AV-Labormodus:
```yaml
sound_detection:
  device: "hw:CARD=adau7002,DEV=0"
  channel: 0
  absolute_dbfs: -60.0
```
Strikte Typ-/Bereichsprüfung, explizites hw-Gerät, Kanal 0 oder 1, Schwelle -90 bis -10 dBFS. Keine automatische Änderung der bestehenden Konfiguration oder Boot-Konfiguration. -60 ist vorläufiger AV-Laborstandard aus Hardwaretest V2; isolierter test_audio.py und SoundDetector-Default unverändert -35. Keine neuen verbindlichen Entscheidungen.

## Lokales IPC v2

Nur bei --lab-av auf beiden Seiten, kein automatisches Downgrade. Kamera-Labormodus --lab-ipc bleibt IPC v1 mit altem Schema. Gleiches Framing, UID/Socket-Schutz, Sequenzprüfung, 100-ms-Polling, 3-s-Lease und OFF-Abgleich nach Reconnect. v2-Anfrage und Antwort tragen version=2. Status ergänzt v1 um:
- audio_initialized (bool)
- sound_active (bool bei MONITORING, sonst null)
- last_sound_at (monotoner Analyseabschluss in s oder null; bleibt nach Inaktivität erhalten, bei fehlender Gesamtgesundheit null)
- audio_age (Alter des letzten Audioanalyseabschlusses in s oder null)
- audio_blocks (Zähler), audio_max_gap (s, maximaler Empfangsabstand), audio_clipped (Zähler)

MONITORING erfordert Audio-Initialisierung, >=101 Blöcke und Audioalter einschließlich Statusalter <=1 s. Veralteter Status/Fortschritt widerruft Freigabe auf beiden Seiten. Rückläufiger Audiozähler wird vom Core abgewiesen. Core entscheidet motion_active ODER sound_active; letzter Ereigniszeitpunkt max(last_motion_at,last_sound_at), null-Werte ignorieren. Nachlauf 30 s, auch kurzes Ereignis zwischen IPC-Abfragen bleibt erhalten. Bei einem Fehler keine Freigabe, Status UNKNOWN nach Trennung. Lokale Erkennung bleibt bei gewöhnlichem IPC-Verlust aktiv; bei Medienfehler Prozessende statt stiller Degradation. Pegelwerte nur in lokalen Media-Diagnoselogs. Keine Änderung des Netzwerk-Wire-Protokolls.

## Hardwaretest

Windows:
    git fetch origin
    git switch feature/child-av
    git pull --ff-only
    scp -r child-client babycam@babycam-child-01.local:~/

Pi: sudo bash ~/child-client/scripts/install.sh
    /opt/babycam/venv/bin/babycam-media --check-config

Beide Prozesse als babycam, ohne sudo. Keine parallelen bisherigen Labormodi oder arecord-Aufnahmen. Terminal 1:
    IPC_DIR=$(mktemp -d /tmp/babycam-av.XXXXXXXX)
    IPC_SOCKET="$IPC_DIR/media.sock"
    echo "$IPC_SOCKET"
    set -o pipefail
    timeout --kill-after=5s 330s /opt/babycam/venv/bin/babycam-media --lab-av --ipc-socket "$IPC_SOCKET" --duration 300 2>&1 | tee ~/babycam-av-media.log
    echo "Media Exit-Code: $?"

Terminal 2: tatsächlichen Socket-Pfad aus Terminal 1 übernehmen, zeitnah starten:
    IPC_SOCKET=/tmp/babycam-av.XXXXXXXX/media.sock
    set -o pipefail
    timeout --kill-after=5s 330s /opt/babycam/venv/bin/babycam-core --lab-av --ipc-socket "$IPC_SOCKET" --duration 300 2>&1 | tee ~/babycam-av-core.log
    echo "Core Exit-Code: $?"

Testzeiten ab gültigem MONITORING beider Prozesse:
0–10 s ruhig/statische Szene; 10–20 s Sprache außerhalb Kamerabild, 20–55 s Ruhe (Encoder OFF ab etwa 50 s); 55–65 s möglichst leise Bewegung im Bild, 65–100 s Ruhe (OFF ab etwa 95 s); 100–110 s Geräusch außerhalb Bild, 110–120 s Ruhe, 120–130 s leise Bewegung, 130–165 s Ruhe (gemeinsamer Nachlauf, kein Encoderneustart, OFF ab etwa 160 s); 165–200 s Sprache außerhalb Bild (längerer VOX-Test), 200–235 s Ruhe (OFF nach 30 s). Rest Ruhe. Zeiten/Abweichungen notieren. Keine Aufnahmen am Kind. Beide Analysen müssen kontinuierlich laufen, ca. 10/50 Hz, keine Kamera-Analyselücke >350 ms nach Warmup, Audio-Fortschritt <=1 s, max. Audio-Empfangsabstand und Clipping dokumentieren, H.264 ca. 25 fps, PTS-Abstand nominal 40 ms (Grenze 120 ms). Core kann nach Mediaende UNKNOWN und Exit 1 melden, dies ist erwartbar; Exit 0 allein ist kein Ereignisnachweis. Auswertung der Logs und unabhängigen Testnotizen erforderlich.

Separater Audio-Ausfalltest: neuen privaten Socket, neue Logs, beide Prozesse im AV-Modus. Bei aktivem Encoder eindeutigen arecord-Prozess des Labors per ps -o pid,ppid,args -C arecord identifizieren (PPID des Medienprozesses prüfen); gezielt `kill -TERM "$AUDIO_PID"` als babycam (vorher AUDIO_PID auf die aktuell geprüfte numerische PID setzen; keine spitzen Klammern eingeben), kein pkill/keine Hardware unter Spannung trennen. Signalzeitpunkt mit date -Ins protokollieren. Media muss Audiofehler melden, Freigabe widerrufen, Encoder/Kamera bereinigen und mit Fehler enden; Core muss FAILED oder nach Socketverlust UNKNOWN melden, kein gültiger Überwachungszustand. Ziel T17 <=3 s Fehlererkennung, tatsächliche Zeit messen, kein garantierter Hardwarestopp. Kein automatischer Neustart bis zur systemd-Integration. Nach beiden Prozessenden nur leeres IPC-Verzeichnis rmdir; vorhandenen Socket nicht blind löschen.

Weitere Teiltests: Core-Ausfall/SIGSTOP im AV-Modus, fehlende Audioquelle, Ressourcen/CPU/RAM/Temperatur bei gleichzeitiger Analyse und Encoding, leise Geräusche, Dauergeräusch, vollständige PCM-Bitprüfung. Opus/GStreamer, gemeinsame Medienzeitbasis, Netzbetrieb, Authentifizierung, Dauerlauf und Betriebsfreigabe offen. T07/T08/T17/T22 und O03/O07/O11 bleiben offen. Keine neuen IDs.

## Software-CI

Run 47320049694 zum Codecommit 3e39a1a: Python 3.11 und 3.13, Ruff-Lint bestanden, 47/47 Python-Dateien formatiert, jeweils 114/114 pytest-Tests bestanden (3,13/3,10 s). 18 zusätzliche AV-Tests gegenüber Audio-V2 (96 Tests); synthetische PCM-/Kamerazustände und echte lokale Unix-Sockets, keine Kamera/Mikrofon/Encoderhardware. Initiale Lint-/Formatbefunde behoben, Prüfregeln unverändert. PR #25 Entwurf gegen feature/child-audio. Kein Merge oder Deployment. Zielhardwareprüfung einschließlich kombinierter Last, Audiofehler und Reconnect weiterhin offen.

## Kombinierter Hardware-Kurztest, 04.12.2026

Nutzerlogs Media (12:00:41–12:05:43) und Core (12:00:46–12:05:42): STARTING 12:00:42,588, MONITORING 12:00:44,976 (2,388 s). Beide Analysen bleiben initialisiert; ca. 10/50 Hz (2966 zusätzliche Kameraanalysen und 14830 zusätzliche Audioblöcke über 296,604 s zwischen erster und letzter MONITORING-Meldung). Letzter Kamerazähler 2987, Audioabschlusszähler 15020 vor Worker-Cleanup; max. Kameraanalyseabschlussabstand 136,3 ms, Audioempfangsabstand 71,5 ms bereits beim ersten MONITORING, danach unverändert. Clipping 0, kein Medienfehler. Max. protokolliertes Audioalter Media 20,5 ms, Core 20,6 ms; keine kontinuierlichen Maximalwerte.

Zwei statt vier Encoderzyklen: beide durch sound=True/motion=False ausgelöst. Zyklus 1 ACTIVE 12:00:57,799, erstes Frame 155,1 ms nach Encoderstart; 2141 Frames, max. protokollierter PTS-Abstand 40,029 ms, IDLE-Auftrag 12:02:23,347, OFF 12:02:23,819 (472 ms). Core HOLD 12:01:53,356 mit 29,87 s Rest, IDLE 12:02:23,322 (29,966 s später); Nachlauf bestätigt. Zyklus 2 ACTIVE 12:02:28,675, erstes Frame 125,2 ms; 4850 Frames bei Abschluss, max. protokollierter PTS-Abstand 40,022 ms; OFF bei regulärem Testende 12:05:43,005. Summe 6991 Frames, ca. 25 fps. Bewegung ohne aktives Geräusch verlängerte Nachlauf (z.B. Core 12:02:47,149 HOLD 19,79 s, 12:02:48,385 motion=True/sound=False ACTIVE 30 s). Beide Quellen gleichzeitig ebenfalls beobachtet. Kein separater Motion-only-Start aus OFF in diesem AV-Test; wiederholte Geräusche in geplanten Ruhephasen verlängerten Encoderbetrieb, ohne unabhängiges Geräuschprotokoll keine Fehlalarmklassifikation. Media Exit 0, Encoder OFF, Kamera geschlossen; Core nach regulärem Mediaende DISCONNECTED/UNKNOWN 12:05:42,660, Exit 1 erwartungsgemäß. Kein unabhängiger Nachweis tatsächlicher Ereignisbeginn-Latenz, PCM-Verluste, AV-Synchronität, Ressourcen oder Opus.

Separater Audio-Ausfallversuch 12:10:36/49: Bash-Syntaxfehler durch mitkopierte Platzhalter-Markierung, kein Signal gesendet. Test offen, aktuelle PID erneut ermitteln, nur numerische PID an kill übergeben. Keine Codeänderung, kein Merge/Freigabe.

## Gezielter Audio-Ausfalltest, 04.12.2026

Wiederholung nach korrigierter Shell-Syntax: date -Ins unmittelbar vor kill -TERM 1592 um 12:16:27,839147366+01:00, Kill Exit-Code 0. Vor dem Ausfall MONITORING, IPC verbunden, Encoder ACTIVE Zyklus 1 und HOLD mit 29,91 s Rest um 12:16:26,473 im Core. Medienlog: 12:16:27,864 Audioaufnahme unerwartet beendet (EOF, audio.py read), 12:16:27,885 FAILED/audio_worker_error, motion=None, 12:16:27,886 sound=None, letzter Geräuschzeitpunkt null. Core 12:16:27,939 DISCONNECTED/UNKNOWN, keine Freigabe. Encoder_final=OFF 12:16:28,326, 564 Frames im Zyklus, Kamera gestoppt 12:16:28,363 und geschlossen 12:16:28,779. Media Exit 1; Core anschließend manuell per Ctrl+C beendet (Exit 130), kein eigenständiges Core-Ende nachgewiesen. Relativ zur date-Referenz ca. 25/46/100/487/524/940 ms; keine exakte Signalzeitmessung. T17-Ziel <=3 s für diese Fehlerart auf dem Kinderclient erreicht. 1722 Audioblöcke bis Fehlerstatus, max. Kameraabstand 137,1 ms, Audioempfangsabstand 72,5 ms, Video-PTS max. 40,017 ms, Clipping 0. Erster kodierter Frame nach 118,64 ms. Fehler während aktivem Encoding und Nachlauf; kein Abwarten des Nachlaufs. Doppelter Traceback durch Ausnahme im Cleanup (AudioWorker.close nach bereits erkanntem Medienfehler), kein zusätzlicher unabhängiger Hardwarefehler belegt; Diagnosevereinfachung für spätere Überarbeitung vorgemerkt. Keine Prüfung physischer Mikrofonunterbrechung, stummer/konstanter oder blockierender Quelle auf Zielhardware, kein Elternclientalarm, kein automatischer Wiederanlauf. Kein weiterer Test dieser konkreten EOF-Fehlerart erforderlich vor Opus-Laborentwicklung. Motion-only-Start aus OFF im AV-Modus, Ressourcen, weitere Fehlerfälle und Langzeittests bleiben offen. Nur Dokumentation geändert; keine Betriebsfreigabe.
