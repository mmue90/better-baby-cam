# Kinderclient – IPC-Laborintegration (03.12.2026)

Status: implementiert, vollständige Software-CI erfolgreich, Zwei-Prozess-Hardware-Kurztest in den beobachteten Funktionen bestanden; Gegenrichtung Medienausfall und weitere Teilprüfungen offen. Aufbau auf feature/child-event-encoding. Kein READY, keine Medienübertragung, kein autorisierter Empfänger, keine Aufzeichnung und keine Dienstaktivierung.

## Lokales Protokoll v1 (nicht das Netzwerk-Wire-Protokoll)

Unix-Stream-Socket /run/babycam/media.sock; Labor-CLI erlaubt einen alternativen absoluten Pfad in einem privaten Verzeichnis. Beide Prozesse laufen vorläufig unter derselben UID. Das Verzeichnis muss dem aktuellen Benutzer gehören, darf kein Symlink sein und keine Gruppen-/Fremdrechte besitzen. Socket 0600; beide Seiten prüfen Linux SO_PEERCRED auf dieselbe UID; genau ein aktiver Client. Kein Schutz vor anderen Prozessen derselben UID oder root; getrennte Dienstkonten/ACL und weitergehende Härtung vor Produktbetrieb offen. Vorhandene Socketpfade nicht automatisch löschen. Aufräumen nur des eigenen Socket-Inodes beim geordneten Ende. Kein TCP-Port.

4-Byte-Big-Endian-Länge, 1–65536 Byte JSON UTF-8 Objekt, doppelte Schlüssel/NaN/Infinity nicht zulässig. Striktes Schema, Version 1, keine Rohmedien. Anfrage: version, type="exchange", request_id (streng fortlaufend ab 1 je Verbindung), encoding_requested (bool). Erste Anfrage immer false. Antwort: version, type="status", request_id passend, status mit published_at, state, reason, motion_active, last_motion_at, samples, max_gap, encoder_state, encoder_cycles, encoder_frames. Monotone Zeit desselben Linux-Systems, Zeitwerte in Sekunden. Ungültige Nachricht: Verbindung schließen, keine Freigabe. Vollständiger Snapshot bei jeder Anfrage, kein separater Event-Push in dieser Revision. Letzter gültiger aktiver Bewegungszeitpunkt bleibt auch bei kurzen Ereignissen erhalten. Polling alle 100 ms plus Antwortzeit; read/drain max. 3 s, Statusalter maximal 1 s. Client prüft Gültigkeit und nicht rückläufige Proben/Publikationszeit. Retry 0,5–2 s. Kein globaler READY-Status.

## Prozesse und Freigabe

Core: StateManager verwaltet gültigen Status, entscheidet via EventManager (30-s-Nachlauf), setzt Status nach Verbindungsverlust zurück. Beim Reconnect zunächst false und tatsächlichen OFF-Status abwarten. Bei noch gültigem Bewegungsereignis kann anschließend ein neuer Encoderzyklus starten. Media: IpcServer eigener asyncio-Thread, MediaBridge mit Lock veröffentlicht Status des Steuerthreads, hält genau den aktuellen Wunsch mit 3-s-Lease. Keine Befehlsqueue, kein Hardwarezugriff im Socketthread. Media prüft lokale Gesundheit und Freigabe im Steuerthread (50-ms-Zyklus), neuer Verbindungs-Epoch erzwingt Abschalten des alten Zyklus. Bei EOF, Protokollfehler oder Timeout Freigabe widerrufen, bei ausbleibender Erneuerung spätestens nach 3 s. Lokale Erkennung bleibt bei gewöhnlichem IPC-Verlust aktiv; H.264 wird wie im bisherigen Labor verworfen. Stopp dauert zusätzlich Steuerzyklus und Hardwarebereinigung; bei blockierenden Hardwareaufrufen keine garantierte Abschaltfrist, externer Supervisor/Watchdog offen. Keine echte Sendeautorisierung; später separate fail-closed Netzfreigabe. Statusstufen DISCONNECTED/SYNCING/CONNECTED/EXPIRED; EXPIRED kann wegen gleichzeitiger Socket-Lesezeitgrenze direkt in DISCONNECTED übergehen.

Die bestehenden --lab-monitor und --lab-events bleiben erhalten. --lab-ipc explizit auf beiden Prozessen. Defaultpfad entsprechend bisherigem config_version 1; --ipc-socket ausschließlich Laborpfad, keine persistente Änderung der YAML-Datei. Health-Monitoring der IPC-Verbindung in StateManager/Client/Main integriert; kein separates health_monitor.py in dieser Revision.

## Zielhardwaretest

Auf Windows: git fetch origin; git switch feature/child-ipc; git pull --ff-only; scp -r child-client babycam@babycam-child-01.local:~/
Auf Pi: sudo bash ~/child-client/scripts/install.sh

Terminal 1 (als babycam, ohne sudo):
    IPC_DIR=$(mktemp -d /tmp/babycam-ipc.XXXXXXXX)
    IPC_SOCKET="$IPC_DIR/media.sock"
    echo "$IPC_SOCKET"
    set -o pipefail
    timeout --kill-after=5s 330s /opt/babycam/venv/bin/babycam-media --lab-ipc --ipc-socket "$IPC_SOCKET" --duration 300 2>&1 | tee ~/babycam-ipc-media.log
    echo "Exit-Code: $?"

Terminal 2 (denselben absoluten Pfad aus Terminal 1 einsetzen):
    IPC_SOCKET=/tmp/babycam-ipc.XXXXXXXX/media.sock
    /opt/babycam/venv/bin/babycam-core --lab-ipc --ipc-socket "$IPC_SOCKET" --duration 260 > ~/babycam-ipc-core.log 2>&1 &
    CORE_PID=$!
    echo "$CORE_PID"
    tail -n 20 ~/babycam-ipc-core.log

Test ruhige Szene: MONITORING, IDLE, OFF. Bewegung: ACTIVE, Encoder ACTIVE. Ruhe >30 s: HOLD, danach IDLE/OFF. Erneute Bewegung: neuer Zyklus, erneute Bewegung innerhalb Nachlauf verlängert. Core während aktiven Encoders anhalten: kill -STOP "$CORE_PID"; sleep 5; kill -CONT "$CORE_PID". Media muss weiter analysieren und Encoder nach Lease-/Sockettimeout stoppen; Log prüfen. Core verbindet sich erneut; bei frischem Ereignis neuer Zyklus zulässig. Core während eines weiteren aktiven Encoders geordnet beenden: kill -TERM "$CORE_PID"; wait "$CORE_PID"; Media muss OFF bei IPC DISCONNECTED melden und weiter analysieren. Core erneut mit gleichem Socketpfad starten (separates Log). Nach geordnetem Mediaende Core muss DISCONNECTED und UNKNOWN melden; kein falscher READY. Testdauer an tatsächlichen Ablauf anpassen; keine Kamera unter Spannung trennen. Nach Ende beider Prozesse leeres IPC-Verzeichnis mit rmdir entfernen; bei verbliebenem Socket zuerst prüfen, dass kein Dienst mehr läuft.

Abnahme lokal: keine Encoderaktivität ohne Core; 30-s-Nachlauf korrekt; keine erneute Initialisierung oder Analyselücke >350 ms; tatsächliche OFF-Meldung bei Core-Ausfall; nach Wiederverbindung gültiger Status und neue Entscheidung; Media beendet sich geordnet. 3 s ist Freigabezeit, nicht garantierte physische Stoppzeit. Core ohne gültigen Status am Laufzeitende Exit 1 erwartbar. Logs beider Prozesse nötig; kein Einsatz am Kind.

## Offene Punkte

T07/T08/T17/T22 nur Teilprüfungen, keine vollständige Abnahme. Audio, IR, manuelle Lease, Peer-Authentifizierung, WebRTC, systemd und Hardware-Watchdog, Ressourcen und Dauerlauf offen. Kein neues verbindliches Entscheidungs-/Test-ID-Schema. IPC-Socketberechtigungen im Produktbetrieb und atomare Sendefreigabe noch zu prüfen. GitHub Actions Run 47034231942 zum Codecommit af22b1e: Python 3.11 und 3.13, Ruff-Lint bestanden, 40/40 Dateien korrekt formatiert, jeweils 81/81 pytest-Tests bestanden (1,71/1,97 s). 18 zusätzliche IPC-/CLI-Tests, inklusive echter Unix-Sockets mit simuliertem Medienzustand, Timeout, konkurrierendem Client, Protokollfehler, Reconnect, Ablauf der Lease, Statusgültigkeit, privatem Verzeichnis, vorhandener Datei und Core-Ereignissteuerung. Keine Kamera und kein physischer Encoder im CI-Lauf. Initiale Lint-/Formatbefunde korrigiert, keine Prüfregeln abgeschwächt. PR #9 ist Entwurf gegen feature/child-event-encoding; kein Merge oder Deployment.

## Zielhardwareprotokoll 03.12.2026

Auswertung der beiden Nutzerlogs babycam-ipc-media.log und babycam-ipc-core.log; keine Rohmedien oder vollständigen Logs eingecheckt. Media STARTING 05:26:59,766, MONITORING 05:27:02,245 (2,479 s), erste Verbindung 05:27:16,571, letzter Status 05:31:58,067 mit 2980 Proben. Zwischen erster gültiger Meldung (22 Proben) und letzter Meldung 2958 Proben in 295,822 s (9,999 Hz). Maximaler protokollierter Analyseabschlussabstand 229,3 ms einschließlich Warmup; keine gemeldete Neuinitialisierung oder Medienfehler. Vor Verbindung Encoder OFF bei ruhiger Szene; Bewegung ohne Core nicht im Log belegt.

Vier Encoderzyklen: 841/418/312/432 Frames (2003 gesamt), erste Ausgabe 120,769/100,277/92,495/87,456 ms ab Encoderstartanforderung, maximale PTS-Abstände 40,008/40,006/40,005/40,006 ms. Beobachtete Media-Logabstände zwischen motion=True und encoder=ACTIVE bei den drei neuen Bewegungsereignissen 285/347/353 ms (keine unabhängige Messung des Bewegungsbeginns). Zyklus 1: Core HOLD 05:27:34,990 Rest 29,83 s, IDLE 05:28:04,829 (29,839 s), Media OFF 05:28:05,375. Erster IPC-Verlust Media 05:28:55,597, OFF 05:28:56,097 (500 ms), Core UNKNOWN 05:28:57,584, Wiederverbindung Media epoch=2 05:28:58,116 (2,519 s nach Verlust). Core meldet OFF und Restnachlauf 12,52 s um 05:28:58,094; Zyklus 3 ACTIVE 05:28:58,361, keine Verlängerung auf 30 s. Core IDLE 05:29:10,664, Media OFF 05:29:11,212. Zweiter IPC-Verlust 05:30:01,609, OFF 05:30:02,092 (483 ms), danach 1160 weitere Analyseproben bis letzter Bericht (2980). Media encoder_final=OFF cycles=4 reason=None 05:31:59,782, Kamera geschlossen 05:32:00,352.

Erster Verlust mit SIGSTOP/CONT-Szenario vereinbar, zweiter mit Core-Ende; tatsächliche Signalzeitpunkte und Prozess-Exitcodes fehlen, daher 3-s-Frist ab Signal nicht quantitativ nachgewiesen. Corelog endet vor Mediaende: Medienausfall bei laufendem Core, erneuter Core-Start nach endgültigem Ende, Bewegung ohne Core und erneute Bewegung innerhalb HOLD in IPC-Betrieb nicht separat belegt. HOLD-Verlängerung bereits im früheren Einprozess-Hardwaretest validiert, nicht als neue IPC-Abnahme ausgeben. Lokaler IPC-Kurztest der beobachteten Funktionen bestanden; verbleibende Teilprüfungen vor vollständiger Abnahme. Keine erneute FD-, Ressourcen- oder Energieprüfung, kein Netzwerk, kein Audio, kein READY. T07/T08/T17/T22 bleiben offen. Nur Dokumentation nachgeführt; nächster Entwicklungsschritt Audio/INMP441 nach Hardwareprüfung, ausstehende IPC-Tests vor Betriebsfreigabe.
