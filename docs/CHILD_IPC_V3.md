# Lokales IPC v3 – fehlertoleranter Medienbetrieb (R20, Stufe 2)

Stand 04.12.2026: implementiert als expliziter Labormodus auf Basis des integrierten main (b7e76eed), PR #28. Zielhardwareprüfung offen. Keine Produkt- oder Netzwerkfreigabe. Alte --lab-ipc (v1), --lab-av (v2) und --lab-resilience (lokal) bleiben getrennt verfügbar, kein Downgrade. Kein Opus; Audiofreigabe nur logisch, Audioanalyse läuft unabhängig weiter. H.264/PCM werden verworfen. Keine Medienaufzeichnung.

## Steuerung und Fehlerdomänen

Beide Prozesse mit --lab-ipc-v3. Media nutzt VideoDomain und AudioDomain aus dem lokal hardwaregetesteten R20-Labor. Core führt decide_domains mit getrenntem Status aus: beide gesund normale ODER-Entscheidung und gemeinsamer 30-s-Nachlauf, isolierter Fehler kontinuierliche Anforderung nur des gesunden Pfads, beide defekt keine Anforderung. Solange mindestens ein Pfad STARTING und der andere nicht vollständig verfügbar ist, bzw. einer noch initialisiert, keine Freigabe. Fehlerzustände bleiben verriegelt, Wiederherstellung separat geplant. Totalausfall im v3-Labor hält den Statusdienst bis Testende/Stop verfügbar; gemeinsame fatalen Prozess-/IPC-Fehler beenden die Laufzeit. Kein READY.

Video-Steuerthread fragt ResilientBridge direkt ab und prüft zusätzlich seine eigene MediaHealth vor dem Reconcile. Kein lokaler Ereignis-Fallback ohne Core, keine zusätzliche erneuerte 0,5-s-Freigabe in v3. Gesunder Videoencoder bleibt bei isoliertem Audiofehler unter gültiger Lease im selben Zyklus. Bei IPC-Verlust wird Encoding angehalten, lokale Analyse läuft soweit gesund weiter. Neuverbindung mit neuer Epoch: erst controller.reconcile(False) im Video-Steuerthread, dann OFF-Quittierung für genau diese Epoch, danach neue Videoanforderungen akzeptieren. Audiofreigabe wartet nicht auf Video-OFF; sie bleibt bis Opus rein logisch. Alte Epoch kann keine neue Freigabe oder Trennung auslösen. Keine Garantie gegen laufende/blockierende native Hardwareoperationen, Prozessabsturz oder andere gemeinsame Fehlerdomänen; unabhängiger Watchdog offen.

## Lokales JSON-Schema

Transport wie v1/v2: privates, dem Benutzer gehörendes Unix-Socket-Verzeichnis; Socket 0600, beidseitige SO_PEERCRED-Prüfung gleiche UID, ein aktiver Client. 4-Byte-Netzwerk-Längenpräfix, maximal 64 KiB, striktes JSON ohne Duplikatschlüssel/NaN, Request-ID strikt aufsteigend ab 1 je Verbindung. 100-ms-Polling, 3-s-Lese-/Anfragefrist und gemeinsame 3-s-Lease. Nach Ablauf kein Aufleben in derselben Verbindung. Kein Netzwerk-Wire-Format, gleiche UID ist keine Produkt-Peer-Authentifizierung.

Erste Anfrage:
```json
{"version":3,"type":"exchange","request_id":1,"video_requested":false,"audio_requested":false}
```
Weitere Anfragen gleiche Felder, unabhängige boolesche Anforderungen. Antwort:
```json
{
  "version": 3,
  "type": "status",
  "request_id": 1,
  "status": {
    "published_at": 100.05,
    "video": {
      "generation": 1, "observed_at": 100.04,
      "state": "MONITORING", "reason": null,
      "motion_active": false, "last_motion_at": null,
      "camera_age": 0.02, "analysis_age": 0.03,
      "samples": 120, "max_gap": 0.14,
      "encoder_state": "OFF", "encoder_cycles": 0,
      "encoder_frames": 0, "encoder_age": null
    },
    "audio": {
      "generation": 1, "observed_at": 100.045,
      "state": "MONITORING", "reason": null,
      "active": false, "last_event": null,
      "age": 0.01, "blocks": 600, "max_gap": 0.07, "clipped": 0
    }
  }
}
```
Zeitpunkte und Alterswerte in Sekunden der lokalen monotonen Uhr, max_gap in Sekunden, Zähler nichtnegativ und <2^53. observed_at je Pfad unmittelbar vor snapshot erfasst, published_at nach beiden. Zustände STARTING/MONITORING/FAILED; Encoder OFF/STARTING/ACTIVE/STOPPING. Bei FAILED Grundstring, andernfalls null. Ereignisfelder außerhalb MONITORING null. generation derzeit fest 1; echte Wiederanlaufgenerationen erst mit Recovery, keine implizite Reinitialisierung innerhalb einer Sitzung. Core verwirft rückläufigen Fortschritt, rückläufige Ereigniszeiten, unzulässigen Rückgang der Zustände/Zähler und Versions-/Schemafehler. Encoderframes dürfen nur bei neuer Encoderzyklusnummer zurückgesetzt werden. Core meldet UNKNOWN nach Socketverlust; ein isoliert veralteter MONITORING-Pfad wird in der Entscheidung wie nicht verfügbar behandelt, mit ipc_video_stale/ipc_audio_stale, nicht als nachgewiesener Hardwaredefekt.

Gesamtstatus maximal 1 s alt. Je Pfad tatsächliches Fortschrittsalter plus verstrichene Zeit seit observed_at: Kamera <=2 s, Bewegungsanalyse <=0,35 s, aktiver Encoder <=1 s, Audioanalyse <=1 s; MediaHealth kann strengere YAML-Grenzen setzen. Gesunder Status allein genügt nicht: Bridge prüft aktuelle Sitzung, Lease, individuelle Frische und Video-OFF-Abgleich. Alte Freigabe bei Stale oder Ausfall verwerfen; neues gültiges Statuspublishing allein erteilt keine neue Freigabe. Nicht verfügbare Pfade werden maskiert, der andere bleibt grundsätzlich zulässig. Keine Freigabe aus global stale, unbekanntem oder beschädigtem Status. Media-Logs zeigen tatsächlich angewandte logische IPC-Freigaben zum Zeitpunkt der Statusabfrage (video_requested/audio_requested, event=IPC_GRANTED/IPC_IDLE, ipc/epoch); Core-Logs zeigen die nächste berechnete Anforderung, keine Empfangsbestätigung. Nachlauf ausschließlich Core; hold_remaining im v3-Media-Log nicht maßgeblich. Physische Encoderabschaltung benötigt zusätzliche Hardwarezeit.

## Hardwaretest (offen)

Lokaler Windows-PC:
```powershell
git fetch origin --prune
git switch feature/child-ipc-v3
git pull --ff-only
scp -r child-client babycam@babycam-child-01.local:~/
```
Pi: `sudo bash ~/child-client/scripts/install.sh` und `/opt/babycam/venv/bin/babycam-media --check-config`. Bisherige lokale VOX-Konfiguration -55 dBFS beibehalten, Code-Default unverändert. Kein Reboot/GPIO-/I²S-Umbau. Keine gleichzeitigen anderen Medienlabore; keine Tests am Kind.

Test 1 (180 s): Terminal 1:
```bash
IPC_DIR=$(mktemp -d /tmp/babycam-v3.XXXXXXXX)
IPC_SOCKET="$IPC_DIR/media.sock"
echo "$IPC_SOCKET"
set -o pipefail
timeout --kill-after=5s 200s /opt/babycam/venv/bin/babycam-media --lab-ipc-v3 --ipc-socket "$IPC_SOCKET" --duration 180 2>&1 | tee ~/babycam-v3-media.log
echo "Media Exit-Code: $?"
```
Terminal 2, Socket-Pfad aus Terminal 1 eingeben:
```bash
read -r -p "Socket-Pfad: " IPC_SOCKET
set -o pipefail
timeout --kill-after=5s 200s /opt/babycam/venv/bin/babycam-core --lab-ipc-v3 --ipc-socket "$IPC_SOCKET" --duration 180 2>&1 | tee ~/babycam-v3-core.log
echo "Core Exit-Code: $?"
```
Vor Core-Verbindung Encoder OFF trotz lokaler Ereignisse. Nach Verbindung und MONITORING durch Sprache/Bewegung Encoder aktivieren. Ruhe >30 s: IDLE/OFF. Erneut aktivieren; während ACTIVE aktuellen arecord-Prozess eindeutig identifizieren (PID/PPID mit Media-Prozess abgleichen), in drittem Terminal:
```bash
ps -ww -o pid,ppid,args -C arecord
read -r -p "Aktuelle arecord-PID: " AUDIO_PID
date -Ins
kill -TERM "$AUDIO_PID"
echo "Kill Exit-Code: $?"
```
Erwartet: IPC weiterhin CONNECTED, DEGRADED, Audio FAILED, Video MONITORING, Video-Anforderung true, Audio false, bestehender Encoderzyklus wächst >35 s. Danach Core gezielt pausieren (tatsächliche Core-PID, nicht timeout/Shell/andere Prozesse; Prozessliste/PPID prüfen), während Media weiterläuft:
```bash
ps -ww -eo pid,ppid,args | grep '[b]abycam-core.*--lab-ipc-v3'
read -r -p "Geprüfte PID des Core-Prozesses: " CORE_PID
ps -ww -p "$CORE_PID" -o pid,ppid,args
date -Ins
kill -STOP "$CORE_PID"
sleep 6
date -Ins
kill -CONT "$CORE_PID"
```
Nur nach eindeutiger PID-Prüfung ausführen; stets CONT senden. Erwartet: Lease widerrufen/IPC getrennt, Encoder OFF trotz DEGRADED, Kameraanalyse weiter; nach CONT neuer Epoch, OFF-Abgleich und neuer Encoderzyklus trotz Motion=False. Tatsächliche Latenzen aus Logs und Signalzeiten messen; 3 s Lease plus physische Stoppzeit nicht mit garantiertem 3-s-Hardwarestopp verwechseln. Exit 1 bei beobachtetem Medienfehler erwartbar, auch nach erfolgreich fortgeführtem Rückfall. Core kann am Media-Testende UNKNOWN melden. Beide Logdateien und Signalzeitpunkte sichern.

Test 2: neuer privater Socket und andere Logdateien, Media --lab-ipc-v3 --duration 90 --lab-fail-video-after 30, Core gleichen Modus. Vor Injektion Encoder aktivieren. Nach Fehler: IPC CONNECTED, DEGRADED, Video FAILED, Encoder OFF, Audio MONITORING, audio_requested=True bei video_requested=False, Audioblöcke ca. 50/s, neue Geräusche möglich. Dies ist kontrollierte Fehlerinjektion, kein physischer Kameradefekt und kein tatsächliches Audioencoding. Test 3: ohne Fehler normaler ODER-/Nachlaufbetrieb, Standby-Audioausfall, Core-Start nach Medienfehler, beide Quellen ausgefallen, Versionsmismatch sowie Media-Neustart bei laufendem Core separat prüfen. Ressourcenmessung, weitere reale Fehlerarten, unabhängige Recovery, getrennte Analyse-/Encoderfehler, Opus/GStreamer, Netz/Autorisierung und Elternclientalarm bleiben offen. T07/T08/T17/T19/T22/R20 keine vollständige Abnahme.

## Software-CI

CI 47337072221, Code-/Testcommit 375c2dc: Ruff-Lint bestanden, 56/56 Dateien korrekt formatiert, je 165/165 Tests Python 3.11 (11,23 s) und 3.13 (11,01 s). 35 zusätzliche Tests gegenüber main (130). Strikte Schemas und Versionen, normale ODER-Ereignisse und Restnachlauf, getrennte Frische, rückläufige Zähler, keine automatische Freigabe durch Statuspublishing, gemeinsame Lease trotz fortlaufend frischem Status, alte Epoch/OFF-Barriere, echte Unix-Sockets mit Core und simulierten Video-/Audiozuständen sowie vollständige R20-Laufzeit mit echten Worker-Threads und simulierten Quellen: Audio-EOF bei OFF oder ACTIVE, Weiterbetrieb ohne Encoderneustart, Stop bei Disconnect, Reconnect im DEGRADED-Modus. Kein echter Kamera-/Audio-/Encoder- oder physischer Stoppzeitnachweis in diesen neuen Tests. Anfängliche Lint-/Formatbefunde behoben, Prüfregeln unverändert. Zielhardwareprüfung und vollständige Abnahme offen; kein Merge.

## Zielhardware-Kurztests, 04.12.2026

Test 1 (180 s), Media 13:55:03,216 bis 13:58:04,174, Core 13:55:08,263 bis Testende: beide MONITORING ab 13:55:06,389, OFF ohne Core bis Verbindung epoch 1 ab 13:55:08,329. Motion-only-Erstereignis 13:55:15,655, Freigabe 13:55:15,861, ACTIVE 13:55:16,019 (+364 ms ab Ereignislog). Core HOLD ab 13:55:22,848 (29,79 s), IDLE 13:55:52,646; Media OFF 13:55:53,133 (487 ms nach Core-IDLE), 919 Frames. Sound-only-Neustart nach kurzem Ereignis 13:55:53,491, ACTIVE 13:55:53,853, cycle 2. Audio-EOF 13:56:11,478, Media DEGRADED +36 ms, Core +78 ms, 3411 Audioblöcke, 443 Frames. Video bleibt bei Motion=False im selben Zyklus aktiv bis IPC-Verlust 13:57:27,724 (76,210 s ab DEGRADED); 2349 Frames nach Stopp, +1906 Frames ab DEGRADED inkl. Stopp. Max. PTS-Lücke 40,018 ms. Media IPC DISCONNECTED 13:57:27,724, OFF +461 ms, Kameraanalyse fortgesetzt. Core UNKNOWN 13:57:30,777, neuer CONNECTED epoch 2 im Media 13:57:31,296, OFF-Abgleich, Freigabe +102 ms, ACTIVE cycle 3 +207 ms. 795 Frames im dritten Zyklus, insgesamt 4063 Frames, 1794 Kameraanalysen, max. Kameraabstand 137,3 ms, Audioempfangsabstand 117,5 ms bereits Startup, Clipping 0. Beide Exit 1 erwartungsgemäß. Geplante Signalzeitpunkte/Exit-Codes der kill-Befehle nicht mitgeliefert: keine exakte Latenz ab SIGTERM/SIGSTOP/SIGCONT und kein isolierter Nachweis des exakten Lease-Ablaufs; beobachteter Disconnect/OFF/Reconnect bestanden. Keine echte Medienübertragung. Test 1 in beobachteten Funktionen bestanden.

Test 2 (90 s), Media 14:04:47,375 bis 14:06:17,417: unerwarteter ALSA-Xrun bereits bei Initialisierung: 'overrun!!! (at least 192.931 ms long)', 'fatal overrun: Success', Audio-EOF-Exception 14:04:47,860, FAILED 14:04:47,898 nach nur 9 Blöcken. Ursache des verzögerten Lesens nicht bestimmt. Aktuelle ALSA-Konfiguration 960 Frames/20 ms Periode, 3840 Frames/80 ms Puffer und --fatal-errors. Libcamera-Initialisierung zeitlich überlappt den Start; mögliche CPU-/I/O-Last oder Scheduling-Verzögerung, keine bestätigte Kausalität. Audio-Maxgap 2,7 ms aus empfangenen Blöcken nicht als Nachweis kontinuierlicher Aufnahme interpretieren. Core CONNECTED ab 14:04:49,100 (Audio FAILED, Video STARTING); Video MONITORING/DEGRADED 14:04:51,711, ACTIVE cycle 1 14:04:51,967 (+256 ms ab DEGRADED) ohne Motion, kein Audio-Encoder. Geplante Video-Fehlerinjektion 14:05:17,386, Media FAILED und beide Freigaben false +2 ms, Core FAILED +14 ms, Media OFF +461 ms, Kamera geschlossen +946 ms. 638 Frames, 284 Kameraanalysen, max. PTS-Lücke 40,033 ms, max. Kameraanalyseabstand 277,1 ms (Startup), 9 Audioblöcke, Exit 1 beider Prozesse. IPC epoch 1 blieb im Totalausfall bis regulärem Testende abfragbar (letzte Core FAILED-Meldung 14:06:13,881). Audio-Startfehler/Rückfall und Totalausfall korrekt behandelt; geplante isolierte Videoausfallprüfung nicht bestanden/auswertbar, weil Audio vorher ausgefallen war. Kein echter Kameradefekt oder Audioencoding geprüft.

Nächster Schritt: Test 2 unverändert mit neuem privatem Socket und getrennten Logs wiederholen; vor Injektion beide MONITORING bestätigen. Bei erneutem unerwartetem ALSA-Overrun zunächst Startlast, ALSA-Aufnahmeparameter und wiederholte Starts untersuchen (isolierter Audio-Test vs. kombinierter Kalt-/Warmstart; CPU/Last, Dmesg, ggf. Puffervergleich 80 vs. 160/240 ms als separate Laborhypothese). Keine Änderung der Fehlergrenzen, kein stilles Ignorieren von Xruns, keine ungeprüfte Puffer-/Startreihenfolgeänderung. Unabhängige Recovery weiterhin geplant. Kein Codeänderung/Deployment/Merge; Hardwareteilabnahme bleibt offen. Test 1 nicht vollständig wiederholen nötig; Signalzeitpunkte falls vorhanden nachreichen.

## Wiederholung Test 2, 04.12.2026

90-s-Media-Lauf 14:11:27,380–14:12:57,463. Beide Pfade MONITORING ab 14:11:30,552, Core-Verbindung epoch 1 ab 14:11:55,148, Encoder OFF/cycle 0. Kein ALSA-Overrun protokolliert. Video-Fehlerinjektion 14:11:57,381, Media DEGRADED +2 ms (1500 Audioblöcke), Core DEGRADED +103 ms (1502 Blöcke), Audiofreigabe im Media +206 ms, Kamera geschlossen +280 ms. IPC epoch 1 bleibt verbunden, video_requested=False/audio_requested=True, auch bei sound=False. 4500 Audioblöcke insgesamt, +3000 nach erster Fehlerstatusmeldung (~50/s über 60 s); Kameraanalysen bei 289, Encoder durchgehend OFF/cycle 0, 0 Frames. Maximaler Kameraanalyseabstand 136,2 ms, Audioempfangsabstand 134,2 ms bereits im Startup. Clipping-Zähler 1 bereits bei erster Audio-MONITORING-Meldung und bis zum Ende unverändert. Kein kontinuierliches Clipping belegt, Einzelursache offen. Beide Exit 1 erwartungsgemäß; Core UNKNOWN erst beim regulären Media-Ende. Isolierter Videoausfall aus Standby, fortgesetzte Audioanalyse und logische Audiofreigabe bestanden. Kein Encoder aktiv vor Injektion, keine neuen Geräuschaktivierungen nach Injektion protokolliert: diese beiden Teilprüfungen im IPC-v3-Modus noch offen (im lokalen R20-Modus C bereits nachgewiesen). Kein Opus, keine echte Übertragung, kein physischer Kameradefekt geprüft. Empfohlen: ein gezielter kurzer Ergänzungstest mit Injektion nach 45 s, Core frühzeitig verbinden, Encoder ACTIVE vor Injektion auslösen, danach sprechen und Sound-Aktivierung prüfen. Nur falls Xrun erneut auftritt Startlast/Puffer separat untersuchen; derzeit unverändert. Test 1 nicht erneut vollständig nötig. Weitere Test-3-Fälle und genaue Signalzeiten Test 1 offen. Keine vollständige R20/T17-Abnahme. Nur Dokumentation; kein Merge.

## Ergänzungstest Videoausfall bei aktivem Encoder, 04.12.2026

90-s-Lauf 14:16:48,196–14:18:18,302; beide MONITORING ab 14:16:51,374, IPC epoch 1 ab 14:16:51,884. Motion-only-Ereignis 14:17:16,685, beide Freigaben +205 ms, Encoder ACTIVE cycle 1 +362 ms. Fehlerinjektion 14:17:18,220 (ca. 30 s nach Laufbeginn statt vorgeschlagener 45 s; Zielzustand ACTIVE erreicht). Media DEGRADED +1 ms, Core +23 ms, video_requested=False/audio_requested=True ohne beobachtete Unterbrechung der Audiofreigabe. Encoder STOPPING +53 ms, OFF +459 ms, Kamera gestoppt +535 ms, geschlossen +747 ms. Encoder 31 Frames bei Fehlerstatus, 32 final, kein Neustart; 294 Kameraanalysen final. 1501 Audioblöcke bei Fehlerstatus, 4501 final (+3000 in ca. 60 s). Drei neue Sound-Aktivierungen im Media 14:18:02,725 / 03,238 / 03,648, im Core 02,806 / 03,329 / 03,747 (81/91/99 ms nach jeweiligem Media-Log; keine Messung ab physischem Geräuschbeginn). Audio bleibt MONITORING, IPC verbunden epoch 1, keine beobachtete Wiederverbindung. Max. Kameraanalyseabstand 139,6 ms, Audioempfangsabstand 120,1 ms, Encoder-PTS-Abstand 40,004 ms, Clipping 0, kein erneuter ALSA-Overrun. Beide Exit 1 erwartungsgemäß. Ergänzungstest bestanden. Test 1, Wiederholung Test 2 aus OFF und Ergänzung aus ACTIVE liefern die vorgesehenen lokalen Kernnachweise. Zusätzliche Test-3-Fälle (IPC-v3-Audioausfall aus OFF, Core-Start nach Medienfehler, Media-Neustart bei laufendem Core, Versionsmismatch auf Hardware), Signalzeiten Test 1, Ressourcen/Langzeit, physische Fehler, Recovery und tatsächliches Audioencoding/Netz/Elternclientalarm bleiben offen. 165/165 Softwaretests je Python-Version unverändert; keine vollständige R20/T17-Abnahme. Nächster Entwicklungsschritt unabhängig wiederanlaufende Medienpfade mit Generationen und erneuter Frischeprüfung; IPC-v3-Kompatibilität explizit behandeln. Keine Puffer-/Codeänderung, kein Merge/Deployment.
