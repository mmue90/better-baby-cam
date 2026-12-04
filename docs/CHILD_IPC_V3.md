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
