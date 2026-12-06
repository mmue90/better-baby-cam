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

## Zielhardwareteilprüfung 04.12.2026

A: 120-s-Laborlauf 14:41:12,012–14:43:12,533. Unbeabsichtigter Start-Xrun (mindestens 109,972 ms laut arecord) während Kamerainitialisierung. Audio-EOF 14:41:13,050, FAILED/BACKOFF 13,129 (38 Blöcke), neuer Audio-Worker gen 2 14,150, HEALTHY 16,203 (+3,153 s ab EOF), logische Audiofreigabe 16,409. Video gen 1 wird während Audio-Warmup gesund, DEGRADED ab 15,635, Encoder ACTIVE cycle 1 ab 15,948 ohne Motion. Erster Backoff 1 s. Nutzer SIGTERM an geprüfte arecord-PID 1352 um 14:41:54,091030310+01:00, Kill Exit 0. Audio-EOF +41 ms, Media DEGRADED +97 ms, Core +161 ms. Zweiter Backoff 2 s (60 s stabiler Betrieb seit voriger Recovery noch nicht erreicht). Gen 3 RESTARTING +2,138 s, HEALTHY +4,185 s, Core MONITORING/RECOVERY_HOLD +4,218 s, logische Audiofreigabe +4,340 s. Video gen 1/cycle 1 und IPC epoch 1 erhalten; 957 Frames bei DEGRADED, 1059 bei HEALTHY, 1063 bei Audiofreigabe (+106), keine beobachtete Unterbrechung/kein Zykluswechsel. Keine PTS-Einzelabstände im Recovery-Log. Zwei neue Sound-Aktivierungen nach Recovery (14:42:23,711 und 14:42:29,960), auch im Core; letzter HOLD ab 14:42:30,646 mit 29,92 s Rest, IDLE 14:43:00,592, Media OFF 14:43:01,079 (+487 ms ab IDLE). Final Video gen 1, 2619 Frames, 1186 Analysen; Audio gen 3, 3789 Blöcke in letzter Generation (38+1996+3789=5823 über alle Generationen). Beide Exit 1 erwartungsgemäß. Neue arecord-PID nach Recovery nicht separat mitgeliefert, funktionaler Neustart anhand neuer Generation und gültiger Analyse nachgewiesen. A bestanden im beobachteten Umfang, zusätzlich echte Xrun-Recovery und zweite Backoff-Stufe bestätigt. Kein Audioencoding/Netz.

B: 120-s-Laborlauf 14:45:09,167–14:47:10,060. Beide MONITORING ab 14:45:12,540, IPC epoch 1, Video OFF/cycle 0 bis Injektion 14:45:54,181 (45 s). Media DEGRADED +5 ms, Core +87 ms, logische Audiofreigabe +210 ms, alte Kamera geschlossen +446 ms, neue Videogeneration 2 RESTARTING +1,031 s, Kamera neu gestartet +1,201 s, HEALTHY +3,604 s, Core MONITORING +3,620 s, Encoder ACTIVE +3,912 s. Audiogeneration 1 unverändert, Audioblöcke 2249 bei Fehlerstatus, 2430 bei HEALTHY, 6000 final (kein Zählerreset, keine protokollierten Audiofehler). Audiofreigabe bleibt nach erster Erteilung während Recovery aktiv, IPC epoch 1 erhalten. Recovery-Hold endet Core IDLE 14:46:27,878 (+30,093 s ab HEALTHY), Media OFF 28,392, erster Zyklus 748 Frames. Neues Sound-only-Ereignis 14:46:47,536, Encoder ACTIVE cycle 2 um 47,898 (+362 ms), 535 Frames im zweiten Zyklus bis regulärem Testende (1283 Frames insgesamt in gen 2, final frames nur letzter Zyklus), 740 Kameraanalysen in gen 2. Beide Exit 1. Kein neuer Overrun. B aus Standby bestanden, tatsächliche Hardware-Neuinitialisierung und Rückkehr in Ereignisbetrieb bestätigt. Geplante Injektion bei bereits ACTIVE und Geräuschereignis während Recovery noch nicht nachgewiesen; kurzer Ergänzungstest mit aktivem Encoder unmittelbar vor Injektion, danach neue Bewegungs-/Audioereignisse. Kein physischer Kameradefekt getestet.

Wiederkehrender Start-Xrun nach früherem IPC-v3-Xrun (192,931 ms): Ursache nicht bewiesen, Recovery mildert Folgen, beseitigt Ursache nicht. Nächster Schritt nach Ergänzung B: reproduzierbare Startlastdiagnose (isolierter Audio- vs. AV-Start, gestaffelte Initialisierung/Puffervergleich nur in getrenntem Versuch); keine stillschweigende Xrun-Unterdrückung, keine Schwellen-/Pufferänderung ohne Messung. Recovery-Logs enthalten derzeit keine Max-Gap-/PTS-/Clipping-Metriken je Generation; für weitere Diagnose ergänzen. Budgetreset nach 60 s, Erschöpfung, blockiertes Cleanup, gleichzeitige Ausfälle und IPC-Verlust während Recovery auf Hardware noch offen; Software-CI unverändert 191/191 je Python-Version. Keine vollständige R20/T17-Abnahme. PR #28 bereits nach main gemergt, PR #29 jedoch in feature/child-ipc-v3 gemergt; Recovery-Stand muss noch nach main integriert werden. Dokumentationsbranch auf integriertem Stand, kein Merge/Deployment.

## Ergänzung B aus ACTIVE, 05.12.2026

150-s-Lauf 11:49:22,010–11:51:52,489. Beide MONITORING 11:49:25,169, IPC epoch 1 ab 25,835. Bewegung 11:50:02,170, ACTIVE gen 1/cycle 1 nach 361 ms. Fehlerinjektion 11:50:22,048 bei ACTIVE (490 Frames/589 Analysen, 3000 Audioblöcke). Media DEGRADED +2 ms, Core +94 ms, STOPPING +53 ms, OFF +462 ms, alte Kamera geschlossen +944 ms. Gen 2 RESTARTING +1,023 s, Kamera gestartet +1,166 s, HEALTHY +3,518 s, Core MONITORING +3,591 s, Videofreigabe +3,725 s, ACTIVE +3,882 s. Audiogen 1 und IPC epoch 1 unverändert, Audiofreigabe durchgehend true während Recovery. Vier neue Sound-Aktivierungen im Media um 11:50:22,510 / 23,417 / 24,337 / 25,054, im Core 22,558 / 23,461 / 24,394 / 25,117 (+48/44/57/63 ms relativ zum jeweiligen Media-Log, nicht zum physikalischen Geräuschbeginn). 176 weitere Audioblöcke bis Video-MONITORING (Media), 194 bis ACTIVE. Neue Sound-/Motion-Ereignisse nach Recovery; Core HOLD ab 11:50:39,441 mit 29,84 s Rest, IDLE 11:51:09,303, Media OFF 09,804 (+501 ms); beide Analysen noch rund 42 s weiter. Final Audio gen 1: 7499 Blöcke; Video gen 1: 491 Frames/594 Analysen; gen 2: 1088 Frames/885 Analysen; gesamt 1579 Frames/1479 Analysen. Beide Exit 1 erwartungsgemäß. Keine protokollierten weiteren Medienfehler oder Xruns; individuelle PTS-/Max-Gap-/Clipping-Metriken fehlen. Ergänzung bestanden, lokale Recovery-Kernprüfungen A/B abgeschlossen. Kein physischer Kameradefekt, keine Opus-/Netzübertragung, keine vollständige R20/T17-Abnahme. Weitere Randfälle (Budgetreset/Erschöpfung, blockiertes Cleanup, gleichzeitige Ausfälle, IPC-Verlust während Recovery), Langzeit/Ressourcen und Ursache der zwei früheren Startup-Xruns offen. Nächster Schritt Startlastdiagnose mit zusätzlicher Telemetrie, danach gezielte Variantenprüfung; keine Puffer-/Schwellenänderung aus diesem Test abgeleitet. PR #30 nach main gemergt (CI 47347819396 erfolgreich); Dokumentation dieses Ergänzungstests auf neuem Aufgabenbranch, keine Codeänderung oder Betriebsfreigabe.

Ergänzung 05.12.2026: optionales Diagnoseprofil mit Generation-Endwerten, Ressourcenmessung und Retry-Budgetreset-Log. Keine Änderung am Recovery-Schema/Standardwerten. Weitere Hardware-Randfälle und Startlastvergleiche im [Abschlussplan](CHILD_MEDIA_DIAGNOSTICS.md).

D4.3 (05.12.2026): Standardstart im Recovery-Modus dynamisch (auch ohne --lab-diagnostics); Video zuerst, Audio nach gesunder Bewegungsanalyse, bei FAILED sofort bzw. nach konfigurierbarem Timeout (4 s Standard). IPC-Server erst nach beiden initialen Startanforderungen. Startkoordination gilt einmalig; Recovery bleibt je Pfad unabhängig. Explizite Vergleichsvarianten weiterhin nur mit Diagnose. D4a/D4c/D4b.2 auf Hardware im Diagnosemodus bestanden; D4b-Stressbefund bleibt offen. Regression des neuen Defaults offen. [Details](CHILD_MEDIA_DIAGNOSTICS.md).

D4.3 Software-CI 47560755541 für Commit 9eac47d bestanden: je 229/229 Tests unter Python 3.11 (18,97 s) und 3.13 (18,62 s), Ruff-Lint und Formatprüfung erfolgreich (67 Dateien). Vier zusätzliche Testfälle gegenüber 225, einschließlich Default-Timeout-Validierung und Recovery-Integration ohne Diagnose. Zielhardware-Regression des neuen Defaults bleibt offen. Kein Merge/Release/Deployment oder Produktfreigabe.

D4.3 Hardware-Regression am 05.12.2026 bestanden: fünf reguläre Recovery-Starts mit implizitem dynamischem Standard ohne Diagnose, 5/5 motion_healthy, Media MONITORING Median 5,188 s, Core 5,272 s, beide Generationen 1, kein Xrun/Recovery, IPC epoch 1 bis regulärem Testende, Cleanup laut Skript bestätigt, 10/10 Throttling 0x0. Keine periodischen Metriken; Encoder durchgehend OFF. D4b-Stressbefund bleibt offen; Startdiagnose im vorgesehenen Umfang abgeschlossen, D5 folgt. Keine Produktfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D6-Erstversuch 06.12.2026: D6a vor Fehlerinjektion wegen arecord-Identitätsprüfung im externen Testskript abgebrochen, kein Xrun/Recovery, beide Worker sauber beendet, Konfiguration unverändert. Runner r2 mit Dateiidentitätsvergleich und detaillierten Identitätsmarkern statt starrem exe-Zielnamen, lokale Selbsttests bestanden; Zielhardware-Wiederholung D6a offen, D6b–f nicht begonnen. Keine Änderung der Medienimplementierung. CHILD_MEDIA_DIAGNOSTICS.md.

D6a Wiederholung mit Runner r2 am 06.12.2026 bestanden (12/12 Prüfungen): tatsächliches ALSA-Binary aplay, acht Identitätschecks erfolgreich, SIGTERM an eigenen arecord-Prozess aus bestätigtem IDLE/OFF. Video-Rückfall ACTIVE +413 ms, Audio gen 2 HEALTHY +3,130 s ab Signal, Backoff 1,027 s, Video gen 1/IPC epoch 1 erhalten. Regulärer 30-s-Recovery-Hold, Encoder OFF 496 ms nach Core IDLE, 822 Frames in einem Zyklus, keine weiteren Fehler/Xruns, vollständiges Cleanup. Media/Core Exit 1 erwartet; Skript Exit 0, Throttling 0x0, Konfiguration unverändert. D6b–f und weitere D6g-Prüfung offen. Keine vollständige R20-Abnahme, keine Codeänderung oder Betriebsfreigabe. CHILD_MEDIA_DIAGNOSTICS.md.

D6b–f Hardwareprüfung 06.12.2026 bestanden: 7/7 Teiltests, 99/99 Prüfungen, mit D6a 111/111. Totalausfall mit IPC epoch 1 erhalten; Budgetreset nach 60,012 s, Backoffs 1,040/2,013/4,042/8,011/16,039 s, EXHAUSTED gen 6 mit weiterlaufendem Video. Core-Pause 8 s, beide Freigaben widerrufen, gesunde Kamera bleibt OFF bis Reconnect epoch 2. Verspäteter Core, Media-Neustart am selben Socket bei laufendem Core und IPC-v3-Ablehnung erfolgreich. Kein unerwarteter Xrun/Fehler, 28/28 finale/Restart-Cleanup-Nachweise, 14/14 Throttling 0x0. D6a–f im definierten Umfang abgeschlossen, D6g gezielte Softwareprüfung noch offen, danach D7. Keine vollständige Produktabnahme; nur Dokumentation. Details CHILD_MEDIA_DIAGNOSTICS.md.

D6g 06.12.2026 bestanden: zehn zusätzliche Softwarefälle für permanente Initialisierungsfehler, EXHAUSTED/BLOCKED, Cleanup-Barriere, alte IPC-Epoch und veraltete Einzel-/Gesamtstatus. CI 47663706659 (eb647e0) je 239/239 Python 3.11/3.13, Ruff und 67 Dateien bestanden. Vorherigen Testaufbaufehler durch zu große Fake-Clock-Zeitverschiebung korrigiert; keine Laufzeitcode-/Konfigurationsänderung. D6 im definierten lokalen Laborumfang abgeschlossen, D7 (30 min/2 h) folgt. Keine vollständige Produktfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D7b 06.12.2026: 2-h-Medienlauf unter natürlicher Haushaltslast vollständig durch Rohlogs belegt, 40 Encoderzyklen/159748 Frames, ca. 88 % Encoderlast im nominalen Messfenster, 25,000 fps, Analyse 10/50 Hz, keine ungeplante Recovery/Xruns, gen 1/epoch 1, finales Worker-Cleanup bestätigt. Media-RSS +272 KiB (5-min-Mediane), Swap 0, Tmax 54,23 °C. Ein Clipping-Sample; Runner-Abschluss fehlt, nur initiales Throttling 0x0, keine weiteren Marker/Exitcodes/End-Konfigurationsprüfung. Ursache des Runner-Abbruchs offen; formaler D7-Abschluss nicht bestätigt, D7a nicht separat ausgeführt. Nachträgliche Rohlog-Auswertung, Systemlogs/Throttling prüfen, keine 2-h-Wiederholung allein wegen unregelmäßiger Reize empfohlen. Keine Laufzeitcodeänderung oder Betriebsfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D7-Nachtrag 06.12.2026: Nutzer schloss SSH kurz nach Start; Runner-Verlust plausibel, kein OOM-Kill laut Nutzer. Boot 16:08:22 vor Test, nachgereicht get_throttled=0x0 im selben Boot. Technische Dauerlaufprüfung abgeschlossen, formaler Runner-Nachweis weiterhin unvollständig (Exitcodes/Endhash/Marker fehlen; Clipping 1, D7a nicht separat). D8 folgt separat; keine Betriebsfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.
