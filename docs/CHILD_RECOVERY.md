# Unabhängige Medien-Recovery – R20 Stufe 3

Stand 04.12.2026: Implementierung auf Branch feature/child-media-recovery, PR #29 auf Basis von PR #28 (IPC-v3-Kernprüfungen hardwaregetestet). Keine Betriebsfreigabe. Technische Laborwerte vorgeschlagen, keine neue verbindliche Entscheidungs-ID. Kein Opus, keine Netzübertragung, keine Aufzeichnung und kein READY.

## Lebenszyklus

Beide Prozesse explizit --lab-recovery (lokale IPC-Version 4). Version 4 ist bewusst inkompatibel zu v3, da Freigaben zusätzlich die konkrete Mediengeneration bestätigen. V1/V2/V3 und lokaler --lab-resilience bleiben als historische Modi getrennt nutzbar; kein Downgrade. Gemeinsame Worker wurden lediglich um Beendigungs-/Cleanup-Nachweise und frühere Audiofehlererfassung ergänzt.

Je Pfad ein RecoveryPath im Medien-Hauptthread; Hardwarestart, -betrieb und -bereinigung weiterhin in den jeweiligen Worker-Threads. Der Supervisor wartet im laufenden Betrieb nicht blockierend auf Join oder Gerätestart; er prüft den Abschluss der Worker. Neue Instanz mit neuem Health-Objekt, neuem Detektor und ggf. neuem Kamera-/Encoderobjekt. Generation beginnt bei 1, steigt bei jedem Wiederanlauf. Zähler und Detektorergebnisse gelten nur innerhalb einer Generation; kein Wiederverwenden alter Ereignisse. Fehler bleibt in derselben Generation verriegelt. Fehleranzeige beim Core auch während BACKOFF/RECOVERING. Keine produktive Gesundheitsbehauptung: MONITORING bedeutet frische Analyse; H.264-Ausgabe wird erst nach gültiger Freigabe mit bestehender Keyframe-/PTS-Prüfung validiert. Audiofreigabe weiterhin rein logisch.

Zustände/Phasen:
- STARTING/INITIAL: erste Initialisierung.
- MONITORING/HEALTHY: frische, initialisierte Analyse; neue Generation mit recovered_at.
- FAILED/BACKOFF: Fehler erkannt, Stop angefordert, nächster Versuch frühestens nach 1/2/4/8/16 s ab Fehlerbeobachtung. Nur nach beendetem Worker und bestätigtem Cleanup. Cleanup-Zeit und Initialisierung zusätzlich zur minimalen Wartezeit.
- RECOVERING/RESTARTING: neue Generation im Warmup; bisheriger Fehlergrund sichtbar, Ereignisfelder null.
- FAILED/EXHAUSTED: fünf Wiederanlaufversuche pro Fehlerfolge ausgeschöpft. Nach 60 s ununterbrochenem gesundem Betrieb wird das Budget zurückgesetzt.
- FAILED/BLOCKED: Cleanup nicht bestätigt, Worker noch nach 6 s blockiert oder Threadstart fehlgeschlagen. Kein neuer Zugriff; explizite spätere Prozess-/Dienstdiagnose erforderlich. Bei Fehler vor nachweisbarer Hardwarefreigabe wird ebenfalls blockiert. Controller mit gebrochenem Encoder-Lebenszyklus gilt konservativ als nicht sicher freigegeben.

Ein gesunder Pfad bleibt während BACKOFF/RECOVERING im kontinuierlichen Rückfallbetrieb (DEGRADED). Bei beiden nicht verfügbar keine Freigabe; IPC und Status bleiben soweit möglich verfügbar. Nach frischer Analyse beider Pfade hält der Core beide Anforderungen bis 30 s nach letzter erfolgreicher Recovery (konfigurierter hold_seconds), überlagert durch normalen Ereignisnachlauf. Kein Rückfallstream ohne IPC. Exit 1 im Labor auch bei erfolgreicher Wiederherstellung eines zuvor fehlerhaften Pfads. Beim Shutdown beide Stopps vor Joins anfordern; gemeinsame Prozessfehler/native Blockaden bleiben Grenze. Keine automatische Wiederherstellung nach unsicherem Cleanup. Quellen-/Analyse-/Encoderfehler noch als jeweilige gemeinsame Audio-/Video-Domäne behandelt.

## Lokale IPC-Version 4

Transport, UID-Prüfung, Sequenz und Längenlimit wie v3; gemeinsamer 3-s-Lease, Gesamtstatus max. 1 s, individuelle Frischegrenzen unverändert. Erste Anfrage:
```json
{"version":4,"type":"exchange","request_id":1,"video_requested":false,"audio_requested":false,"video_generation":null,"audio_generation":null}
```
Weitere Anfragen bestätigen die empfangene Generation je Pfad, positive Ganzzahl <2^53. true ohne Generation ungültig. Eine nicht mehr aktuelle Generation kann nur diesen Pfad nicht freigeben, ohne die gesunde andere Freigabe zu widerrufen. Neue Publikation allein erteilt keine Freigabe. Nach Reconnect wie v3 zuerst beide false. Video muss OFF-Abgleich des tatsächlichen Steuerthreads für aktuelle Epoch UND aktuelle Videogeneration quittieren. Alte Generation/Epoch kann keine Quittierung für neue liefern. Lokale gleiche UID ist keine Produkt-Peer-Authentifizierung.

Status wie v3, je Pfad zusätzliche Felder recovery_phase, retry_count (0..5), retry_in (s, nur BACKOFF, sonst null), recovered_at (lokal-monotone Sekunden der erfolgreichen Initialisierung neuer Generation, sonst null). Generation nicht mehr fest 1; Status RECOVERING mit letztem Fehlergrund und unbekannten Ereignissen. Core prüft Zeit- und Zählerfortschritt innerhalb der Generation; keine Rückkehr aus FAILED in derselben Generation, keine rückläufige Generation. Neue Generation darf Zähler zurücksetzen. Polling kann Zwischenzustände überspringen, deshalb keine Pflicht zur Beobachtung jeder einzelnen Generation. Der Media-Bridge prüft Frische und aktuelle Generation bei jeder Freigabe; ein veralteter Einzelstatus wird nicht als gesund betrachtet. Core protokolliert Anforderungen, Media protokolliert angewandte logische Freigaben. Kein READY und kein Netzwerk-Wire-Format.

## Hardwaretests (offen)

Windows im Repository:
```powershell
git fetch origin --prune
git switch feature/child-media-recovery
git pull --ff-only
scp -r child-client babycam@babycam-child-01.local:~/
```
Pi: `sudo bash ~/child-client/scripts/install.sh` und `/opt/babycam/venv/bin/babycam-media --check-config`. Vorherige lokale Empfindlichkeit -55 dBFS beibehalten, 20-ms-Perioden/80-ms-ALSA-Puffer unverändert. Keine anderen Medienlabore parallel. Nur Labor ohne Kind.

A: Audio-EOF bei laufendem H.264-Encoder. Terminal 1:
```bash
IPC_DIR=$(mktemp -d /tmp/babycam-recovery.XXXXXXXX)
IPC_SOCKET="$IPC_DIR/media.sock"
echo "$IPC_SOCKET"
set -o pipefail
timeout --kill-after=5s 140s /opt/babycam/venv/bin/babycam-media --lab-recovery --ipc-socket "$IPC_SOCKET" --duration 120 2>&1 | tee ~/babycam-recovery-audio-media.log
echo "Media Exit-Code: $?"
```
Terminal 2, sofort den angezeigten Socket-Pfad eingeben:
```bash
read -r -p "Socket-Pfad: " IPC_SOCKET
set -o pipefail
timeout --kill-after=5s 140s /opt/babycam/venv/bin/babycam-core --lab-recovery --ipc-socket "$IPC_SOCKET" --duration 120 2>&1 | tee ~/babycam-recovery-audio-core.log
echo "Core Exit-Code: $?"
```
Beide MONITORING abwarten, durch Bewegung/Sprache Encoder ACTIVE auslösen. In Terminal 3 aktuellen arecord-Prozess eindeutig identifizieren, PID/PPID mit Media-Prozess abgleichen, nur nach Prüfung:
```bash
ps -ww -o pid,ppid,args -C arecord
read -r -p "Geprüfte PID des arecord-Prozesses: " AUDIO_PID
date -Ins
kill -TERM "$AUDIO_PID"
echo "Kill Exit-Code: $?"
```
Erwartet: Audio FAILED/BACKOFF -> RECOVERING/RESTARTING gen 2 -> MONITORING/HEALTHY. Video generation 1 und Encoderzyklus unverändert durch Recovery, Frame-/Analysezähler weiter steigend. IPC epoch unverändert. Neue arecord-PID kontrollieren, nach Rückkehr Geräusche auslösen. Ruhe >30 s nach letztem Ereignis/Recovery, Encoder regulär OFF. Keine erneute Tötung des neuen arecord-Prozesses im selben Test. Exit 1 wegen beobachtetem Fehler erwartet. Messung ab Signalzeitpunkt nur wenn vorhanden.

B: Video-Recovery bei aktivem Encoder. Neuer privater Socket, Media gleiche Parameter zusätzlich --lab-fail-video-after 45, eigene Logs babycam-recovery-video-media.log und babycam-recovery-video-core.log. Core früh verbinden, 30–40 s Encoder ACTIVE auslösen. Bei Injektion Video FAILED/BACKOFF -> RECOVERING gen 2 -> MONITORING; alte Kamera vollständig geschlossen, neue Kamera initialisiert, H.264 startet erst nach neuem Generationsabgleich. Audio generation 1, Zähler fortlaufend, neue Geräusche vor/während/nach Wiederanlauf prüfen. Nach Recovery/Nachlauf Ruhe. Keine physische Kameratrennung bei laufender Versorgung. Injektion prüft lokalen Lifecycle, nicht echten Kameradefekt.

Weitere Tests offen: Audiofehler aus Standby, beide Quellen gleichzeitig, wiederholte echte Fehler/Backoff/Erschöpfung, blockiertes Cleanup, IPC-Verlust in Recovery und erneute Freigabe, Startup-Xrun-Reproduzierbarkeit/Startlast, Ressourcen und Langzeit. Softwaretests mit Fake-Clock und echten Unix-Sockets, simulierten Quellen/Encoder; kein Zielhardware-Nachweis. R20/T17/T19/T22 nicht vollständig abgenommen. Vor Produktbetrieb Recovery pro Quelle/Analyse/Encoder, produktive Authentifizierung, tatsächliches Opus/WebRTC, unabhängiger Watchdog und Elternclient-Alarmvalidierung. Kein Merge/Release/Deployment.

## Software-CI

CI 47345077195, Code-/Testcommit d0ed159: je 191/191 Tests Python 3.11 (14,72 s) und 3.13 (15,01 s), Ruff-Lint bestanden, 63/63 Dateien korrekt formatiert. 26 zusätzliche Tests gegenüber IPC-v3 (165). Fake-Clock-Tests für fünf Backoffs, Budgetreset, keine Wiederöffnung vor Abschluss, BLOCKED/Erschöpfung, Shutdown, strikte Generationen/Versionen, alte Quittierungen und Anfragen, unabhängige Freigaben, Recovery-Hold, Lease-Verlust sowie CLI; echte Unix-Sockets und Worker-Threads mit simulierten Quellen in beiden Ausfallrichtungen (ALSA-EOF im Audio-Worker, kontrollierter Video-Fehler, neue Generation, gesunder Pfad und dessen Zähler/Encoderzyklus erhalten). Hardwaretest offen. Anfangs Lint-/Formatbefunde und eine Float-Grenzabweichung beim Backoff behoben; Restzeit auf vorgesehenes Intervall begrenzt, Testtoleranz 1e-9 s. Prüfregeln unverändert. Kein Merge/Deployment.
