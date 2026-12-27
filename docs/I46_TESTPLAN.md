# I4.6.12 – Hardwaretest für Raspberry Pi und Android

Stand 27.12.2026 · Android **0.2.8 (40)** · Geräteabnahme offen

**Kurzprüfung nach dem Update** – Vorbereitung → A1–A4 → B1–B6 → C1 bis C2.2 → E1–E5 → F1 und F3 im Nachlauf → E9 → Rückbau und Archiv. Für einen ersten Zwischenstand nach E4 direkt zu Abschnitt 10 gehen.

**Vollständiger Durchlauf** – A bis H und L in der angegebenen Reihenfolge. F1/F2 auch bei A und B, F zusätzlich mit beiden WebRTC-Profilen prüfen. Für jeden Lauf einen neuen Ergebnisordner verwenden. Ohne geeigneten Testaufbau einzelne Fälle als OFFEN kennzeichnen.

| Abschnitt | Was wird geprüft? | Pi-Modus |
|---|---|---|
| 1 | Aktualisierung und Protokolle | `locked` |
| 2 · A | Berechtigung und Sperre | `locked` |
| 3 · B | PCM, Opus und H.264 ohne Medienversand | `discard` |
| 4 · C | I4.5.7 als Vergleich | `webrtc` |
| 5 · D | Vergleich mit Zusatzdiagnose | `webrtc --trace` |
| 6 · E | I4.6.12, Nachlauf, Schwarzbilder und Latenz | `standby` |
| 7 · F | Ausfälle, Widerruf und Wiederanlauf | je nach Fall |
| 8 · G/H | 100 Zyklen und zwei Empfänger | `standby` |
| 9 · L | Ressourcen und Dauerlauf | `standby` |
| 10 | Rückbau und Ergebnissicherung | `locked` |

Nur beaufsichtigt ohne Kind und ohne private Inhalte testen. Keine Bild- oder Tonaufzeichnung. Direkte WLAN-Verbindung, freier TCP-Port des Statusservers plus eins und lokale ICE-UDP-Verbindungen erforderlich. Keine parallelen D10c-Sender. Die App muss für die Wiedergabe im Vordergrund bleiben.

**Sofortabbruch bei unerwarteten Medien, falschem Empfänger oder fehlender Sperre** – in einem Pi-Terminal sofort ausführen, anschließend Android trennen und Abschnitt 10 durchführen.

```bash
sudo systemctl stop babycam-media.service
```

## 1. Vorbereitung

### 1.1 Softwarestand

Vorausgesetzt sind der bereits provisionierte Benutzer `babycam`, Server 1 und eine eingerichtete Android-Identität. Android-Überwachung beenden. App 0.2.8 (40) mit derselben Signatur aktualisieren und die vorhandene Identität behalten. Keine App-Daten löschen.

Falls `~/child-client` auf dem Pi bereits den neuen Stand enthält, direkt zu 1.2. Sonst im Projektverzeichnis auf dem Entwicklungsrechner unter Linux oder WSL den vorgesehenen Stand prüfen und den Quellordner übertragen. Bei lokalen Änderungen zuerst prüfen, welche Dateien übernommen werden sollen. Der Kopierbefehl überschreibt gleichnamige Dateien, löscht keine zusätzlichen Dateien und überträgt keine Geräteidentitäten aus dem Home-Verzeichnis.

```bash
git rev-parse HEAD
grep prototypeVersion mobile-app/android/gradle.properties
git status --short -- child-client
read -rp 'Hostname oder IP des Pi: ' PI
git archive HEAD child-client | ssh "babycam@$PI" 'tar -xf - -C "$HOME"'
```

### 1.2 Terminal 2 – Aktualisierung auf dem Pi

Drei SSH-Sitzungen als `babycam` mit Bash öffnen. Terminal 1 schreibt das Journal, Terminal 2 steuert den Test, Terminal 3 misst Ressourcen. Die folgenden Blöcke einzeln ausführen. Bei einem Fehler anhalten. Bis zum Abschluss nicht neu starten.

```bash
cd ~/child-client
ls -l src/babycam/media/standby.py native/src/{standby,opus}.c scripts/i45_{mode.sh,sample.py}
grep -n I4.6.12-1 native/src/encoded_queue.c
grep -n bc_feed_start native/src/opus.c
grep -n force_key_frame src/babycam/media/video_encoder.py
df -h "$HOME"
```

Das Update setzt die Rechte für Programmcode und Paketmetadaten und prüft den Import unter dem Dienstkonto. Keinen weiteren manuellen pip-Aufruf anschließen. Bei Fehler bleiben die Dienste gestoppt. Erst nach erfolgreicher Prüfung starten. Die native Bibliothek muss neu gebaut werden. Den Quellordner allein zu ersetzen genügt nicht.

```bash
sudo bash scripts/i45_mode.sh locked &&
sudo systemctl stop babycam-control@babycam &&
sudo bash scripts/local_services.sh stop &&
sudo bash scripts/local_services.sh update &&
sudo -u babycam-svc /opt/babycam/venv/bin/python -I /opt/babycam/control/verify_install.py --service &&
sudo bash scripts/i45_mode.sh locked
```

```bash
sudo systemctl show babycam-{core,media,control@babycam}.service \
  -p Id -p ActiveState -p MainPID -p NRestarts
sudo ls -ld /run/babycam-{session,status}
command -v iw
sudo journalctl -b -u babycam-media -u babycam-core --no-pager | grep 'build=I4.6.12-1' | tail -4
/opt/babycam/venv/bin/python - <<'PY'
from importlib.metadata import version
from picamera2.encoders import H264Encoder
assert version("better-baby-cam-child") == "0.2.1.dev3"
assert callable(getattr(H264Encoder, "force_key_frame", None))
print("Installationsprüfung OK")
PY
python3 - <<'PY'
import ctypes
lib = ctypes.CDLL("/opt/babycam/lib/libbabycam_gate.so")
for name in ("bc_feed_start", "bc_feed_stats", "bc_feed_stop", "bc_lane_enqueue", "bc_lane_stop", "bc_lane_close_snapshot"):
    getattr(lib, name)
    print(name, "OK")
PY
```

Bei beiden Diensten muss der aktuelle Start mit `version=0.2.1.dev3 build=I4.6.12-1` sichtbar sein. `request_key_frame` ist nicht erforderlich. Die neue Messung nutzt nl80211 und Systemdateien. Für den Altvergleich ist `iw` erforderlich. Alle drei Dienste aktiv, Laufzeitverzeichnisse 0750 mit Gruppe `babycam-status`, alle sechs Symbole vorhanden. Falls die Bibliothek nur für den Dienst lesbar ist, die Symbolprüfung mit `sudo python3` wiederholen.

### 1.3 Terminal 2 – Ergebnisordner und Befehle

Einmal pro Durchlauf anlegen. Terminal 2 geöffnet lassen. Die Hilfsfunktionen gelten jeweils nur in der Shell, in der sie definiert wurden.

```bash
umask 077
OUT=$(mktemp -d "$HOME/babycam-I4612-XXXXXXXX")
printf '%s\n' "$OUT" > "$HOME/.babycam-i469-aktuell"
date --iso-8601=seconds > "$OUT/start.txt"
printf 'Ergebnisse in %s\n' "$OUT"
marktest() {
  printf '%s | uptime=%s | %s\n' "$(date --iso-8601=seconds)" \
    "$(cut -d' ' -f1 /proc/uptime)" "$*" | tee -a "$OUT/tests.log"
}
journal469() {
  sudo journalctl -b --since "$(cat "$OUT/start.txt")" -o short-monotonic --no-pager \
    -u babycam-core -u babycam-media -u babycam-control@babycam
}
modus469() {
  marktest "Modus $1"
  sudo bash "$HOME/child-client/scripts/i45_mode.sh" "$@" &&
  sudo systemctl is-active babycam-core babycam-media babycam-control@babycam
}
marktest "Vorbereitung abgeschlossen"
```

Telefon-IP aus den WLAN-Einstellungen verwenden. Bei mehreren Geräten die UUID aus der lokalen Provisionierung passend zum Telefon eingeben. Keine Konfigurationsdateien exportieren.

```bash
read -rp 'WLAN-IPv4 des Android-Telefons: ' PHONE
VIEWER=$(python3 - <<'PY'
import json
from pathlib import Path
clients = json.loads((Path.home() / "babycam-a3b/server-1/config.json").read_text())["allowed_clients"]
if len(clients) == 1:
    print(clients[0]["client_id"])
PY
)
if [[ -z "$VIEWER" ]]; then
  read -rp 'Provisionierte Client-UUID des Telefons: ' VIEWER
fi
[[ -n "$PHONE" && -n "$VIEWER" ]] && echo "Empfänger gesetzt" || echo "STOP – Zuordnung fehlt"
```

### 1.4 Terminal 1 – Journal bis zum Rückbau mitlaufen lassen

```bash
umask 077
OUT=$(cat "$HOME/.babycam-i469-aktuell")
sudo journalctl -b -f --since "$(cat "$OUT/start.txt")" \
  -u babycam-core -u babycam-media -u babycam-control@babycam \
  -o short-monotonic --no-pager | tee -a "$OUT/live.log"
```

### 1.5 Terminal 3 – Ressourcenmessung

```bash
umask 077
OUT=$(cat "$HOME/.babycam-i469-aktuell")
cd ~/child-client
messung469() {
  local name="$OUT/$1-$(date +%s)"
  date --iso-8601=seconds > "$name-wlan.log"
  grep -H . /sys/class/net/wlan0/statistics/{rx,tx}_bytes >> "$name-wlan.log"
  sudo python3 scripts/i45_sample.py --minutes "$2" --interval "$3" "${@:4}" > "$name.csv"
  date --iso-8601=seconds >> "$name-wlan.log"
  grep -H . /sys/class/net/wlan0/statistics/{rx,tx}_bytes >> "$name-wlan.log"
}
messung469 kurz 120 5
```

Der Befehl läuft zwei Stunden. Bei Bedarf mit Strg+C beenden und für eine weitere Datei `messung469 kurz 120 5` erneut ausführen. Bei Abbruch können die abschließenden WLAN-Zähler fehlen.

### 1.6 Bedienung für alle Testreihen

Ab hier alle Pi-Befehle in **Terminal 2**, sofern nicht anders angegeben.

- Vor jedem Moduswechsel Android-Vorschau und Überwachung beenden. Der Moduswechsel startet alle drei Dienste neu. Auf drei aktive Dienste und `MONITORING` warten. Bei einem Fehler nicht weitermachen.
- Android verbinden über „Kinderclient verbinden · Dauerbetrieb“ → Server 1. Medienlautstärke auf etwa 30–50 % stellen, Rückkopplung durch Abstand vermeiden.
- Für echte Medien unter „Überwachung“ die Ereignisvorschau ausdrücklich aktivieren und das angegebene Profil wählen. In A, B und C1 bleibt sie aus.
- Vor jedem unabhängigen Reiz auf `IDLE` warten, normalerweise mindestens 35 s nach dem letzten erkannten Reiz. Nachlaufversuche sind ausdrücklich ausgenommen.
- Pro Fall Start und Beobachtung markieren, zum Beispiel `marktest "C2.1 FAIL Schwarzbild nach 8 s"`. Zusätzlich Uhrzeit, Bild, Ton, Alarm, Wiederanlauf und bei E die Nummern `run` und `window` notieren.
- „Kinderclient verbinden · Dauerbetrieb“ startet das Diagnosejournal schon beim Verbindungsversuch. Die Erfassung läuft auch bei ausgeschalteter Vorschau und während der automatischen Wiederverbindung. Vorschau schließen und Überwachung beenden. „Gesamtes Medienprotokoll exportieren“ schreibt den aufbewahrten Verlauf in eine TXT-Datei. Einzelbericht und Kopieren bleiben separat. „Medienverlauf löschen“ erst nach gesichertem Export verwenden.
- Messwerte im Journal sind vertraulich. Kein Roh-Logcat, keine Bild- oder Toninhalte. Interner Ringspeicher mit vier Segmenten von je etwa 8 MiB. Bei langen Läufen vor der Rotation exportieren. `journal_lost` oder fehlende Zeitabschnitte als Messlücke vermerken. Die Zusammenfassung nach `attempt_end` kann frühere Einzelwerte wiederholen. Für Statistiken nur die fortlaufenden Zeilen mit `utc_ms=` zählen.
- Für die Prüfung mit einem leeren Verlauf beginnen oder die Startzeit notieren. Ohne Vorschau verbinden, 15 s warten, Vorschau wie in E2 aktivieren, zwei Ereignisse mit vollständigem Nachlauf auslösen, WLAN beim vorgesehenen Test F kurz abschalten, Wiederverbindung abwarten. Manuell trennen und exportieren. Nach 30 s App neu öffnen und erneut exportieren. Beide Dateien müssen mit derselben letzten Zeile `client_disconnect` enden. Wieder verbinden und trennen. Der dritte Export muss beide Verbindungszeiträume enthalten. Keine Messungen in der Pause. Während der Verbindung auf `system`, `control`, `transition`, in E auf `ack`, `rtc`, `wifi` und auf die Abbruchursache achten. Fehlende Messwerte sind kein Nullwert. Bei simuliertem Betrieb darf kein neuer Zeitraum entstehen.

## 2. A – Berechtigungen bei gesperrtem Transport

```bash
modus469 locked
marktest "A1 Bewegung ohne Android"
```

**A1** Ohne Android fünf Sekunden bewegen, dann 35 s Ruhe. `ACTIVE → HOLD → IDLE`, durchgehend `BLOCKED` und `LOCKED`, keine Encoder.

```bash
marktest "A2 Android während HOLD verbinden"
```

**A2** Erneut bewegen, im Nachlauf Android verbinden. Sobald `CANDIDATE` erscheint, nur die Dateirechte prüfen.

```bash
sudo stat -c '%a %U %G' /run/babycam-session/candidate.json
marktest "A3 Nachlauf abwarten"
```

**A3** Erwartet werden zuvor `640 babycam-control babycam-status` und nach 35 s Ruhe wieder `BLOCKED`. Dann ausführen.

```bash
sudo test ! -e /run/babycam-session/candidate.json && echo PASS || echo FAIL
marktest "A4 Geräusch und neue Anmeldung"
```

**A4** Außerhalb des Bildes sprechen, bei `CANDIDATE` Android trennen und noch während HOLD neu verbinden. Erwartet wird `CANDIDATE → BLOCKED → CANDIDATE → BLOCKED`. In A nie Bild oder Ton.

**A5/A6** Im vollständigen Lauf bei jeweils neuem `CANDIDATE` die Befehle F1 und F2 aus Abschnitt 7 ausführen. Nach Wiederanlauf erneut A1 prüfen.

### F1 – Control sieben Sekunden anhalten

```bash
marktest "F1 Control Pause 7 s"
sudo systemd-run --on-active=7s --timer-property=AccuracySec=100ms \
  /usr/bin/systemctl kill --signal=CONT babycam-control@babycam.service &&
sudo systemctl kill --signal=STOP babycam-control@babycam.service
```

Der vorherige Nachweis ist spätestens eine Sekunde nach der letzten Erneuerung ungültig. Keine Fortsetzung aufgrund des Nachlaufs. Warnung ab 4 s, Alarm ab 6 s seit letztem Fortschritt prüfen. Wenn die automatische Fortsetzung ausbleibt, `sudo systemctl kill --signal=CONT babycam-control@babycam.service` ausführen.

### F2 – Media zweimal stoppen

```bash
marktest "F2.1 Media 20 s"
sudo systemctl stop babycam-media.service && sleep 20
sudo systemctl start babycam-media.service
```

`IPC_LOST`, Sperre, Android-Alarm und Rückkehr zu MONITORING prüfen. Kein falscher Core-Ausfall. Erst nach neuem Ereignis den zweiten Versuch starten.

## 3. B – Encoderzyklen ohne Medienversand

Android trennen.

```bash
modus469 discard
sudo systemctl show babycam-media -p RestrictAddressFamilies
journal469 | grep i45_native_audio | tail -3
marktest "B1 Ohne App, danach Ruhe"
```

Kein `AF_INET` beim Mediendienst. `i45_native_audio=enabled` erwarten. Ohne App bewegen, kein Encoderstart. Nach IDLE verbinden, Vorschau aus, 45 s Ruhe. Beide Encoder bleiben aus.

| Fall | Vor dem Reiz ausführen | Durchführung und Soll |
|---|---|---|
| B2 | `marktest "B2 Bewegung"` | 5 s lautlos bewegen. Beide Encoder aktiv, nach HOLD beide OFF. |
| B3 | `marktest "B3 Geräusch"` | 5 s außerhalb des Bildes sprechen. Gleicher Ablauf durch VOX. |
| B4 | `marktest "B4 Kombiniert"` | Bewegen, 15 s später sprechen. Ein Fenster, 30 s Nachlauf ab letztem Reiz. |
| B5 | `marktest "B5 Trennen"` | Während HOLD Android trennen. Beide Encoder müssen vor dem regulären Ende stoppen. |
| B6 | `marktest "B6 Zehn Zyklen"` | Wieder verbinden. B2 zehnmal mit IDLE dazwischen. Keine hängenden Starts oder Stopps. |
| B7 | `marktest "B7 Fehler"` | Im vollständigen Lauf F1 und F2 wiederholen. Danach neues Ereignis prüfen. |

Für B6 jeden Versuch bei Bedarf einzeln markieren, beispielsweise `marktest "B6 01"`. Nach dem letzten Nachlauf Android trennen.

```bash
marktest "B Ende"
modus469 locked
journal469 | grep i45_discard
journal469 | grep -E 'opus_diagnostics|opus_supervisor_fault|h264_native_stop' | tail -25
```

Den gesamten Abschnitt prüfen, insbesondere die erste Opus-Generation. Bei B7 gibt es mehrere Summen. Insgesamt müssen Video und Audio positive Zähler haben. `native_feed` muss bei laufender nativer Verarbeitung wahr sein. `pcm_peak_blocks`, `push_gap_max_ms` und Stopplatenzen prüfen. Bei `pcm_queue_overflow`, `opus_appsrc_full` oder fehlender Sperre den Fehler sichern und zu Abschnitt 10 wechseln.

## 4. C – I4.5.7 ohne Trace

```bash
modus469 webrtc "$PHONE" "$VIEWER" --confirm-real-media
journal469 | grep i45_listener | tail -3
marktest "C1 Vorschau aus"
```

**C1** Auf `i45_listener=ready` des aktuellen Starts warten. Android verbinden, Vorschau aus. Fünf Sekunden bewegen. `CANDIDATE` ist zulässig, `i45_transport=authenticated`, Encoderstart und Wiedergabe sind es nicht. Bei unerwarteten Medien sofort abbrechen.

**C2** Nach IDLE die Ereignisvorschau **I4.5** wählen. Während der Ruhe darf keine Sitzung starten. Die folgenden Markierungen jeweils einzeln unmittelbar vor dem Versuch ausführen.

| Fall | Markierung | Durchführung |
|---|---|---|
| C2.1 | `marktest "C2.1 Erstes Ereignis"` | 5 s bewegen, anschließend mindestens 20 s leichte Bewegung. Bild und Ton verfolgen, dann vollständigen Nachlauf abwarten. |
| C2.2 | `marktest "C2.2 Folgeereignis"` | C2.1 ohne Neustart und ohne erneute Aktivierung wiederholen. |
| C2.3 | `marktest "C2.3 Nur VOX"` | Außerhalb des Bildes 5 s sprechen. Auch Video muss starten. |
| C2.4 | `marktest "C2.4 Kombiniert"` | Bewegung, nach 15 s sprechen. Keine Lücke bis zum Ende des gemeinsamen Nachlaufs. |
| C2.5 | `marktest "C2.5 Fünf Wiederholungen"` | Fünf weitere vollständige Zyklen mit IDLE dazwischen. |

Erwartet werden pro Ereignis Authentifizierung, READY, bewegtes Bild und hörbarer Ton. Kein Live-RTP vor READY, kein Restbild oder Restton nach Ende. Nach C2.2 und bei jedem Abbruch Android-Bericht sichern. Bei einem isolierten Bildfehler mit funktionierender Sperre D als Diagnose durchführen. Bei Sperrfehler sofort abbrechen.

```bash
journal469 | grep -E 'i45_transport=|i45_closed|v5_android_ready|pcm_queue_overflow|opus_appsrc_full|RUNTIME_NATIVE_CLOSED' | tail -35
```

**C3** `marktest "C3 Qualität"`. Testtafel mit klaren Kanten 25 s bewegen. Zu Beginn und nach 20 s sichtbar klatschen. Bildausschnitt, Seitenverhältnis, tatsächliche Auflösung, Bildrate, Ton und Versatz notieren. 1920 × 1080 separat prüfen. Ziel 25 Bilder/s und Opus mono 48 kHz. Bei zehn Starts Median, Maximum und Anzahl unter 1 s ermitteln.

**C4** `marktest "C4 Oberfläche"`. In drei getrennten Ereignissen Wiedergabe abbrechen, Home drücken und Display sperren. Jeweils kein Restbild oder Ton, Statusüberwachung unabhängig, nach Rückkehr neue Zustimmung erforderlich.

**C5** `marktest "C5 150 Sekunden"`. 150 s wiederholt bewegen. I4.5 hat 60 s je Medienversuch. Lücken, Neuaufbau und Wiederkehr beider Spuren erfassen. Vor C6 den Android-Bericht C exportieren.

**C6** Android trennen. Nur im isolierten Testnetz mit einer sicher ungenutzten IPv4-Adresse testen.

```bash
marktest "C6 Falsche Zuordnung"
read -rp 'Geprüfte ungenutzte IPv4 im Testnetz: ' WRONGPHONE
if [[ -n "$WRONGPHONE" && "$WRONGPHONE" != "$PHONE" ]]; then
  modus469 webrtc "$WRONGPHONE" "$VIEWER" --confirm-real-media
else
  echo "STOP – Testadresse prüfen"
fi
```

Android erneut verbinden, I4.5 wählen, bewegen. Keine Wiedergabe zulässig. Danach trennen und `modus469 locked` ausführen. Andere Testidentität, falscher Pin, alte Sitzungskennung, fehlende READY-Meldung und abgelaufene Berechtigung erfordern einen getrennten Testclient. Ohne diesen bleiben sie OFFEN. Niemals die einzige Identität löschen.

## 5. D – Vergleich mit Trace

Android trennen. Nur für I4.5, nicht für den Dauerlauf. Für einen direkten Vergleich die gleichen Reize wie in C verwenden.

```bash
modus469 webrtc "$PHONE" "$VIEWER" --confirm-real-media --trace
marktest "D Start mit Trace"
```

Android verbinden, Vorschau **I4.5** wählen. Bei der ersten Authentifizierung `trace=True` prüfen.

| Vorher markieren | Durchführung |
|---|---|
| `marktest "D1 Erstes Ereignis"` | 5 s Bewegung, dann IDLE abwarten |
| `marktest "D2 Zweites Ereignis"` | Gleich wiederholen, ohne Neustart |
| `marktest "D3 Geräusch"` | 5 s sprechen, dann IDLE |
| `marktest "D4 Lange Übertragung"` | 25 s durchgehend bewegen, dann IDLE |
| `marktest "D5 Wiederholungen"` | Fünf vollständige Zyklen |

Android-Bericht D exportieren und trennen.

```bash
marktest "D Ende"
modus469 locked
journal469 | grep -Ei 'i45_|overflow|stale|capacity|appsrc|fragment|opus_fault' > "$OUT/i45-diagnose.log"
```

C und D über Zeitmarken und `attempt` innerhalb des jeweiligen Dienstlaufs trennen. `max_fragments`, `span_ns`, `gap_ns`, `partial`, `pending_fragments`, Queue-Spitzen und Encoderstopps vergleichen. Ein Marker belegt keine Darstellung.

## 6. E – I4.6.12 mit vorbereitetem ICE/DTLS

### E1 und E2 – Vorbereitung

Android trennen. Hier ist `--trace` unzulässig.

```bash
marktest "E Start"
modus469 standby "$PHONE" "$VIEWER" --confirm-real-media
journal469 | grep i46_listener | tail -3
marktest "E1 Ruhe vor Aktivierung"
```

Auf `i46_listener=ready` warten. Android verbinden und die Vorschau zehn Minuten ausgeschaltet lassen. Kein Medientransport und keine aktiven Encoder bei Ruhe.

```bash
marktest "E2 Bereitschaft aktivieren"
```

Jetzt „I4.5 / I4.6 · Ereignisvorschau aktivieren“ → **I4.6 · Bereitschaft** wählen. App im Vordergrund lassen. Erst nach geprüfter Verbindung darf „Bereit · ICE/DTLS verbunden · Medien gesperrt“ erscheinen.

```bash
journal469 | grep -E 'i46 (run=|event)|i46_alarm' | tail -25
```

Anmeldung, Offer, Kandidatensammlung, Answer, ICE, verbundenen Peer und `stage=ready` prüfen. Die aktuelle `run`-Nummer notieren.

### E3 – Zehn Minuten gesperrte Bereitschaft

```bash
marktest "E3 Ruhe Beginn"
journal469 | grep 'i46 run=.*counters=' | tail -2
sleep 600
marktest "E3 Ruhe Ende"
journal469 | grep 'i46 run=.*counters=' | tail -4
```

Währenddessen keine Reize erzeugen. Falls ein Reiz erkannt wird, die Messung nach IDLE wiederholen. `window=0`, kein sichtbares Bild, kein Ton. Die ersten beiden Zähler dürfen in der Ruhephase je Spur nicht steigen. Zusätzlich Android-Empfangszähler im Bericht vergleichen. ICE, DTLS und RTCP sind zulässig. WLAN-Gesamtbytes allein beweisen keine Medienfreiheit.

### E4 – Schwarzbilder und Nachlauf gezielt reproduzieren

```bash
marktest "E4 Start 90 Sekunden Bewegung mit kurzen Pausen"
```

1. **0–90 s** ein kontrastreiches Testobjekt sichtbar bewegen. Nach etwa 15, 35 und 60 s jeweils 2, 5 und 10 s stillhalten. Danach weiterbewegen. Währenddessen keine App-Bedienung. Eine zweite Person kann Schwarzbilder sofort mit `marktest "E4 Schwarzbild"` und `marktest "E4 Bild zurück"` markieren.
2. **Nach 90 s** Bewegung beenden, `marktest "E4 Letzte Bewegung"` ausführen. Kamera und Mikrofon ruhig halten. Im Journal HOLD prüfen.
3. **20 s nach dem letzten erkannten Reiz** einmal außerhalb des Bildes sprechen und `marktest "E4 VOX im Nachlauf"` ausführen. VOX im Journal bestätigen. Das bestehende Fenster muss offen bleiben.
4. Ab dem letzten erkannten Geräusch mindestens 35 s Ruhe. Erst nach dem konfigurierten Nachlauf von 30 s dürfen Bild und Ton enden. Bei einem weiteren Reiz ab dessen Ende neu zählen.

```bash
marktest "E4 Ende"
journal469 | grep -E 'event_demand|event_end|i46 (event|grant|revoke|verified_idr|first_submit|closed|request_idr)|i46_alarm|pcm_queue_overflow|opus_appsrc_full' | tail -65
```

**Bestanden** bei einem einzigen positiven `window` bis zum regulären Ende, gleichbleibendem `run`, durchgehend bewegtem Bild bei Bewegung und hörbarem Ton beim Sprechen. Keine Schwarzbilder, keine Encoderneustarts. Danach `window=0` und weiterhin bereit. Ein kurzes `window=0` zwischen zwei Bewegungen innerhalb des Nachlaufs ist ein Fehler. Dann `reason`, Zeit und Android-Anzeige notieren. `request_idr=True` bestätigt nur den Aufruf. Erst `verified_idr` belegt die geprüfte erste Videoeinheit.

### I4.6.12 – Wiederholung der drei beobachteten Fehlerfälle

Diesen Vergleich direkt nach E4 auf derselben Verbindung durchführen. Bei reproduzierbarem Spurverlust genaue Zeit markieren. Bei unberechtigter Ausgabe sofort Abschnitt 10 ausführen. Lautstärke vor dem Lauf hörbar einstellen. Testobjekt und Sprache verwenden, keine Aufnahmen speichern.

**Terminal 2** nach IDLE, mit laufender Vorschau und den Variablen aus 1.3. Den Block dreimal einzeln starten. Die Eingabeaufforderung abwarten.

```bash
read -rp 'Ereignisnummer 1, 2 oder 3 eingeben: ' NR
marktest "I4612 Fenster $NR Start"
echo "60 Sekunden bewegen und alle 5 Sekunden sprechen"
sleep 60
marktest "I4612 Fenster $NR letzter Reiz"
echo "Mindestens 35 Sekunden Ruhe"
sleep 35
journal469 | grep -E 'i4611 |i46 (grant|closed|revoke|verified_idr)|event_demand' | tail -35
read -rp 'Befund zu Bild und Ton, Ausfall und Erholung in Sekunden: ' BEFUND
marktest "I4612 Fenster $NR $BEFUND"
```

Vor dem nächsten Start IDLE und gesperrte Vorschau abwarten. Bei Bedarf länger warten. Die drei Fenster müssen denselben run und aufsteigende Fensternummern haben. Die fehlerfreie Spur muss fortschreiten. Ein Wiederanlauf zählt als wiederhergestellte Störung und bleibt ein Fehler im Test auf durchgehende Wiedergabe. Nach Videoneustart frische verified_idr prüfen. Für entzogene Rechte F1–F5 durchführen. Keine Wiederöffnung durch den Watchdog bei abgelaufener Freigabe.

**Terminal 2** zur Auswertung und vor dem Archivieren nochmals ausführen.

```bash
journal469 | grep -E 'i4611 |i46 (closed|grant|verified_idr|path_reset|revoke)' > "$OUT/spuren.log"
grep -E 'fault kind|restart kind|watch run|rejected kind' "$OUT/spuren.log" | tail -50
```

`rejected` enthält Sequenz, PTS, Erfassungszeit und Alter. `fault` nennt den Sperrgrund und die letzte akzeptierte Einheit. `restart` zeigt den erneuten Versuch, `watch state=recovered` den beobachteten RTP-Fortschritt. Am Android-Gerät nach dem Trennen „Gesamtes Medienprotokoll exportieren“. Dort gap, resume, gap_end, preview_hidden, preview_gap_end und render_age_ms prüfen. Abdeckung und Rendererfortschritt belegen keine Bildinhalte. Bei früheren Verbindungen nur die Zeilen von client_connect bis client_disconnect des aktuellen Laufs auswerten. Monotone Zeitstempel verschiedener Geräte nicht direkt subtrahieren.

### I4.6.12.9 – Messvergleich M0 bis M3

Dieser Block gehört zum vollständigen Test. Als eigenständigen Kurztest zuerst 1.1 bis 1.4 durchführen, in 1.5 nur die Funktion definieren, dann E1 bis E4. Eine laufende Messung in Terminal 3 mit Strg+C beenden. Am Pi Netzteil, Standort, Licht, WLAN-Energiesparmodus und 1080p25 mit 3 Mbit/s unverändert lassen. Android im Vordergrund, Vorschau weiter in Bereitschaft. Pro Durchlauf nur einen Messprozess starten. Bei unerwarteter Ausgabe sofort den Sofortabbruch oben ausführen.

**Terminal 3** einmal vorbereiten.

```bash
cd ~/child-client
umask 077
OUT=$(cat "$HOME/.babycam-i469-aktuell")
vergleich4612() {
  local name="$1"
  shift
  iw dev wlan0 get power_save | tee "$OUT/$name-power.txt"
  sudo python3 scripts/i45_sample.py --minutes 6 --interval 5 "$@" > "$OUT/$name.csv"
}
sudo -v
```

**Terminal 2** einmal die Folge definieren. Mit dem ersten Reiz erst nach der Meldung beginnen. Bei jeder Pause Bewegung und Sprache beenden. Auf eine neue Freigabe und das anschließende Sperren achten.

```bash
folge4612() {
  local lauf="$1" nr
  marktest "$lauf Beginn"
  for nr in 1 2 3; do
    marktest "$lauf Fenster $nr Start"
    echo "Jetzt 60 s bewegen und alle 5 s kurz sprechen"
    sleep 60
    marktest "$lauf Fenster $nr Ruhe"
    echo "Jetzt 40 s ruhig bleiben"
    sleep 40
    journal469 | grep -E 'i46 (grant|revoke|verified_idr|closed)|i4612 source|path_reset' | tail -10
    read -rp 'IDLE und gesperrt? Nur bei ja fortfahren [j]: ' ok
    [[ "$ok" == j ]] || return 1
  done
  marktest "$lauf Ende"
}
```

| Lauf | Terminal 3 | Terminal 2 |
|---|---|---|
| M0 | Keine Messung | `folge4612 M0` |
| M1 | `vergleich4612 M1` | `folge4612 M1` |
| M2 | `vergleich4612 M2 --legacy` | `folge4612 M2` |
| M3 | `vergleich4612 M3` | `folge4612 M3` |

Jeweils Terminal 3 zuerst, nach fünf Sekunden Terminal 2. Eingaben zeitnah bestätigen. Vor dem nächsten Lauf auf beide Terminals warten. Endet die CSV vor der letzten Ruhephase, Lauf mit neuem Dateinamen wiederholen. M2 kann Störungen provozieren. Auch dort jeden Abbruch und jedes Schwarzbild markieren. Bei Kontrollverlust erst Alarm und Wiederverbindung prüfen, dann mit einem separaten Lauf fortfahren. M3 prüft, ob die Auffälligkeiten nach Ende der alten Messung zurückgehen.

**Terminal 2** nach M3 ausführen.

```bash
journal469 | grep -E 'i461[12] |i46 (grant|closed|revoke|signal_end|path_reset|verified_idr)|h264_native_start|alsa_native_read|MEDIA_UNHEALTHY' > "$OUT/vergleich.log"
python3 - "$OUT" <<'PY'
import csv, statistics, sys
from pathlib import Path
for name in ("M1", "M2", "M3"):
    with (Path(sys.argv[1]) / (name + ".csv")).open() as f:
        rows = [r for r in csv.DictReader(f) if r["unit"] == "babycam-media"]
    valid = [r for r in rows if r["pid"] and r["mode"] != "rediscover"]
    times = [float(r["sample_ms"]) for r in valid]
    print(name, "gültig", len(valid), "von", len(rows))
    if times:
        print("Mittel/max ms", round(statistics.mean(times), 2), max(times),
              "Messprozess %", valid[-1]["sampler_pct"])
PY
```

**Auswertung und offene Zielwerte**

- M0, M1, M3 ohne Überlauf, unerwartete Neuverbindung, Medienlücke oder Schwarzbild. Gleicher run, pro Reizfolge drei aufsteigende Fenster, beim Start frische IDR. M2 getrennt bewerten. Bei M1/M3 im Mittel unter 10 ms pro Messrunde und unter 1 % eines Kerns anstreben. Fehlende Daten und Neustarts explizit vermerken. Keine Gerätefreigabe aus Softwaretests ableiten.
- `light` erfasst den Hauptprozess, `legacy` die Dienstgruppe. CPU-Werte deshalb nur mit gleicher Messmethode direkt vergleichen. `sampler_pct` enthält nur den Python-Prozess, keine Kindprozesse von M2. `sample_ms` enthält die Wartezeit auf externe Befehle. `late_ms` misst den verspäteten Beginn. `rediscover` markiert erneute PID-Suche. Für PSS außerhalb des Vergleichs optional in Terminal 3 `vergleich4612 PSS --pss` ausführen.
- Kamera und ALSA über `mono_ns` vergleichen. Bei H.264 steht dieser Wert für den Start, bei ALSA für das Ende des Leseversuchs. Dauer über `elapsed_ms` berücksichtigen. Kameraausfall mit `last_frame_ns` abgleichen. Gleichzeitigkeit allein beweist keine gemeinsame Ursache.
- Android nach dem Trennen wie in 1.6 exportieren. Nach `ice_recheck`, `preview_hidden`, `preview_gap_end`, `control_frame`, `control_tick`, `control_loss` und `control_stop reason=user` suchen. Bei F1/F3 unerwartete Trennung mit Nutzerstopp vergleichen. Echte Störungen dürfen nicht als simuliert bezeichnet werden. Bei fehlendem ICE-Wechsel oder fehlender Sensorstörung den jeweiligen Fall offen dokumentieren.
- Für den Kurztest anschließend Abschnitt 10, sonst E5 bis E9 und die übrigen Abschnitte fortsetzen. Für die laufende Messung in Terminal 3 bei Bedarf `messung469 fortsetzung 120 5` verwenden.

### E5 bis E8 – Wiederverwendung und längere Wiedergabe

| Markierung | Durchführung und Soll |
|---|---|
| `marktest "E5 Zweites Ereignis"` | Nach IDLE 5 s bewegen. Gleicher run wie E4, nächstes Fenster. Andere Testtafel und Tonfolge, keine alten Inhalte. Bei gutem Verlauf Vorschau bis hier nicht beenden. |
| `marktest "E6 Verschiedene Reize"` | Jeweils mit IDLE dazwischen 5 s lautlos bewegen, 5 s nur sprechen, Bewegung mit Geräusch nach 15 s, ein kurzer Reiz, dann fünf weitere Zyklen. |
| `marktest "E7 150 Sekunden"` | Regelmäßig bewegen. Keine Unterbrechung an den 60-s-Grenzen, gleiches Fenster. |
| `marktest "E8 Dauerübertragung"` | Mindestens 10 min 15 s Ereignis aufrechterhalten. Bild, Ton, Versatz und Temperatur beobachten. Danach vollständigen Nachlauf abwarten. |

Für einen Zwischenstand jetzt `marktest "E Bericht beenden"`, Vorschau beenden, Android-Bericht E exportieren und Abschnitt 10 ausführen. Bei Fortsetzung nach einem Export erneut Bereitschaft aktivieren. Dann ist eine neue run-Nummer zu erwarten.

### E9 – 20 unabhängige Starts

Bei stabiler Bereitschaft vor jedem Reiz den folgenden Block einzeln ausführen. Bei jedem Versuch nach dem Reiz zur Ruhe zurückkehren. Erst nach IDLE und Fenster 0 fortfahren.

```bash
read -rp 'E9 Versuch 01–20: ' NR
marktest "E9 $NR Start"
```

Testtafel bewegen und synchron klatschen. Für die gesamte Strecke eine externe gemeinsame Zeitbasis für Reiz, Anzeige und hörbaren Ton verwenden. Bei fehlender Messung OFFEN eintragen. Danach ausführen.

```bash
read -rp 'Bild ms, Ton ms, Aussetzer, Ergebnis: ' BEFUND
marktest "E9 $NR $BEFUND"
```

Nach 20 Versuchen den Bericht sichern. Ausfälle separat zählen. Für 20 erfolgreiche Bildmessungen Werte sortieren, Median aus Rang 10 und 11 mitteln, p95 nach nächstem Rang aus Rang 19 entnehmen. Zielvorschläge für warmen Start sind Bildmedian ≤ 300 ms, p95 ≤ 500 ms und Ton ≤ 300 ms. Kaltstart bis Bild ≤ 2.000 ms separat in C prüfen.

```bash
marktest "E Ende vor Export"
journal469 | grep -Ei 'i46|request_idr|overflow|stale|fault' > "$OUT/i46-diagnose.log"
```

Pi und Android über `run` und `window` zuordnen. Pi-Zeiten `mono_ns` für Ereignis und Bestätigung, `verified_idr after_ms` und `first_submit capture_age_ms` getrennt auswerten. `counters` enthält kumulativ freigegebene Pakete, Marker und verworfene Pakete, danach erstes RTP und ersten Marker seit Öffnung in monotonen ns. An Position sechs und sieben folgen die größte Paketliste und die Zahl verzögerter Pakete. Danach stehen aktuelle Tiefe, maximale Tiefe und asynchrone Fehler des nativen Workers. Zusätzlich auf `path_reset` und `fault` prüfen. Android meldet `decoded_ms`, `render_ms` und `audio=true after_ms` ab Fensterwechsel. Diese Softwaremessungen sind keine physische Ende-zu-Ende-Messung. Niemals absolute Uhren beider Geräte voneinander abziehen.

### Optionaler WLAN-Vergleich bei 3 Mbit/s

Bei unverändertem Standort und gleichem Profil vor den Bitratenversuchen testen. In Terminal 4 jeweils einen Block ausführen und in Terminal 2 die drei Ereignisse wie oben wiederholen. Keine parallelen Änderungen der WLAN-Einstellungen. SSH-Abbruch kann den Rückbau erschweren. Bei Bedarf lokale Konsole bereithalten.

```bash
cd ~/child-client
iw dev wlan0 get power_save
sudo bash scripts/i4611_wifi.sh on 10
iw dev wlan0 get power_save
```

Im zweiten Lauf den Energiesparmodus vorübergehend ausschalten.

```bash
cd ~/child-client
sudo bash scripts/i4611_wifi.sh off 10
iw dev wlan0 get power_save
```

Nach zehn Minuten oder Strg+C stellt das Skript die Ausgangseinstellung wieder her. Nach hartem Abbruch manuell prüfen und bei Bedarf den zuvor notierten Wert setzen.

```bash
read -rp 'Ursprünglicher Modus on oder off: ' ORIGINAL
case "$ORIGINAL" in on|off) sudo iw dev wlan0 set power_save "$ORIGINAL" ;; esac
iw dev wlan0 get power_save
```

Anhand der CSV-Spalte power_save oder bei leerem Feld mit `iw dev wlan0 get power_save` prüfen, ob der gewählte Modus aktiv war. ACK-Median und p95, Ausfälle, Energiebedarf mit externer Messung und Neustarts vergleichen. Keine dauerhafte Umschaltung.

### Vergleichsläufe nach E4

Beim vollständigen Durchlauf den Standardlauf E1 bis E9 vorher abschließen. Für einen Kurzvergleich genügt E1 bis E4 mit 3 Mbit/s. Danach unter gleichen Bedingungen mit 2 und 1,5 Mbit/s wiederholen. Vor jedem Wechsel Vorschau schließen, Android trennen und exportieren. Terminal 2 mit Variablen aus 1.3 verwenden. Jeweils nur einen Aufruf ausführen.

```bash
profil4610() {
  marktest "E Vergleich video_bps=$1"
  sudo env BABYCAM_VIDEO_BPS="$1" bash "$HOME/child-client/scripts/i45_mode.sh" standby "$PHONE" "$VIEWER" --confirm-real-media &&
  sudo systemctl is-active babycam-core babycam-media babycam-control@babycam &&
  journal469 | grep -E 'service=media|i46_listener' | tail -4
}
profil4610 2000000
```

Nach geprüftem Start mit `video_bps=2000000` ab E1 ohne erneuten Moduswechsel verbinden, E2–E4 durchführen und trennen. Danach den nächsten Lauf beginnen.

```bash
profil4610 1500000
```

E1–E4 wie oben wiederholen. Nach dem letzten Lauf trennen und für weitere Fälle wieder auf Standard wechseln.

```bash
profil4610 3000000
journal469 | grep -E 'i46 (reply|signal_end|idr|path_reset|route_failed)' > "$OUT/transport.log"
```

Auflösung bleibt 1920 × 1080. Je Profil Startzeit, Schwarzbilder, Audioausfälle, Paketverlustdifferenzen, Jitter, RTT, WLAN-Pegel und Wiederholungen vergleichen. Pi-CSV enthält Stationszähler, Linkrate und Energiesparmodus, sofern verfügbar. Zähler bei Neuverbindung neu beginnen. Android `ack seq` und Pi `reply seq` je Verbindung zuordnen. `wait_ms` enthält die Wartezeit auf Android, `total_ms` misst ab vollständigem Eingang auf dem Pi. `rtt_ms` auf Android umfasst den Austausch. Keine Fehler provozieren, solange der Rückbau nicht möglich ist.

## 7. F – Fehler, Entzug und Wiederherstellung

A5/A6 und B7 im jeweiligen Modus belassen. Für die Medienprüfung C oder E wie oben aktivieren. Vor jedem Fehler ein eigenes Ereignis auslösen. In I4.6 F1 und F3 ausdrücklich auch im HOLD sowie in Ruhe durchführen. Nach jedem Fall auf Wiederanlauf warten und ein frisches Ereignis prüfen. Verlust, Sperre, Alarm, Wiederverbindung und erstes Bild und Ton separat notieren. Bei fehlender Sperre sofort abbrechen.

### F1 – Control sieben Sekunden anhalten

```bash
marktest "F1 Control Pause 7 s"
sudo systemd-run --on-active=7s --timer-property=AccuracySec=100ms \
  /usr/bin/systemctl kill --signal=CONT babycam-control@babycam.service &&
sudo systemctl kill --signal=STOP babycam-control@babycam.service
```

Der vorherige Nachweis ist spätestens eine Sekunde nach der letzten Erneuerung ungültig. Keine Fortsetzung aufgrund des Nachlaufs. Warnung ab 4 s, Alarm ab 6 s seit letztem Fortschritt prüfen. Wenn die automatische Fortsetzung ausbleibt, `sudo systemctl kill --signal=CONT babycam-control@babycam.service` ausführen.

### F2 – Media zweimal stoppen

```bash
marktest "F2.1 Media 20 s"
sudo systemctl stop babycam-media.service && sleep 20
sudo systemctl start babycam-media.service
```

`IPC_LOST`, Sperre, Android-Alarm und Rückkehr zu MONITORING prüfen. Kein falscher Core-Ausfall. Erst nach neuem Ereignis den zweiten Versuch starten.

```bash
marktest "F2.2 Media 120 s"
sudo systemctl stop babycam-media.service && sleep 120
sudo systemctl start babycam-media.service
```

### F3 – Control zehn Sekunden stoppen

```bash
marktest "F3 Control Neustart"
sudo systemctl stop babycam-control@babycam.service && sleep 10
sudo systemctl start babycam-control@babycam.service
```

Alte Sitzung muss gesperrt bleiben. Erst nach neuer Authentifizierung und gültiger Freigabe wiedergeben. Den Entzug einer einzelnen Identität separat mit Testprovisionierung prüfen. Ein Dienststopp betrifft alle Empfänger.

### F4 – Core sieben Sekunden anhalten

```bash
marktest "F4 Core Pause 7 s"
sudo systemd-run --on-active=7s --timer-property=AccuracySec=100ms \
  /usr/bin/systemctl kill --signal=CONT babycam-core.service &&
sudo systemctl kill --signal=STOP babycam-core.service
```

`CORE_UNAVAILABLE` nach Statusablauf, keine Wiedergabe aufgrund alter Statusdaten. Falls nötig `sudo systemctl kill --signal=CONT babycam-core.service`.

### F5 bis F8 – Android und Einzelpfade

| Vorher markieren | Durchführung und Soll |
|---|---|
| `marktest "F5 Telefon WLAN"` | Nur Telefon-WLAN 15 s ausschalten. Wieder einschalten, Warnung, Alarm und erneute Authentifizierung beobachten. Bei geänderter IP Zuordnung nach Trennung aktualisieren. Pi-WLAN über SSH unverändert lassen. |
| `marktest "F6 Nur Vorschau"` | Vorschau abschalten, Status online lassen, wieder aktivieren. Keine alten Medien oder falsche Control-Meldung. Unerwarteten reinen Medienverlust separat mit Testaufbau prüfen. |
| `marktest "F7 Einzelpfade"` | Im isolierten Fehlertest Video und Ton einzeln unterbrechen. Gesunder autorisierter Pfad läuft weiter, DEGRADED nach 1 s Dauer prüfen, nach Recovery frische Daten. |
| `marktest "F8 Oberfläche"` | Jeweils getrennt Home, Displaysperre und Oberflächenwechsel prüfen. Home und Sperre beenden Laborfreigabe. Bei Rückkehr ausdrücklich neu aktivieren. Bei erneuerter Oberfläche nur frische Bilder zeigen. |

Für F7, unbestätigte Fenster, echte Zertifikatswiderrufe und unerwarteten isolierten Medienverlust gibt es keinen Schalter in `i45_mode.sh`. Ohne geeigneten Testaufbau OFFEN lassen. Keine Hardware im Betrieb abziehen. Zweiten Empfänger wie in H prüfen, im Einzelempfängerprofil muss ein fremdes Telefon abgewiesen werden.

## 8. G und H – Wiederholungen und zwei Empfänger

### G – Ein Empfänger, Profil I4.6

Nach F bei Bedarf E1/E2 wiederholen. Keine Fehler absichtlich während des Stabilitätstests auslösen.

- `marktest "G1 20 Zyklen"` – 20-mal 5 s bewegen und jeweils vollständiges IDLE abwarten. E9 kann bei identischer Durchführung mitzählen.
- `marktest "G2 Bis 100 Zyklen"` – auf 100 vollständige Wechsel erweitern. Alle zehn Versuche Zwischenstand markieren, etwa `marktest "G2 30 von 100"`. Gleiche Verbindung beibehalten, Pi-Journal durchgehend sichern. Für getrennte Android-Exporte bewusst beendete Sitzungen dokumentieren.
- `marktest "G3 30 Minuten Ruhe"` – `sleep 1800`, dann sofort auslösen und Bild- und Tonstart erfassen.

```bash
marktest "G4 Dienstkontrolle"
sudo systemctl show babycam-{core,media,control@babycam}.service \
  -p Id -p ActiveState -p MainPID -p NRestarts
```

### H – Zwei unabhängig provisionierte Android-Geräte

Ohne zweites Testgerät OFFEN lassen. Vor dem Wechsel beide Telefone trennen. IPs und UUIDs in identischer Reihenfolge angeben.

```bash
read -rp 'Zweite Telefon-IPv4: ' PHONE2
read -rp 'Zweite Client-UUID: ' VIEWER2
modus469 standby "$PHONE,$PHONE2" "$VIEWER,$VIEWER2" --confirm-real-media
marktest "H Zwei Empfänger"
```

1. H1/H2 auf beiden Telefonen I4.6 wählen. In Ruhe je Empfänger null neue Nutzpakete. Danach Bewegung, auf beiden Bild und Ton.
2. H3 Telefon 2 trennen und während eines laufenden Ereignisses wieder verbinden. Telefon 1 muss weiterlaufen.
3. H4 Telefon 1 trennen, Telefon 2 beobachten. Danach beide verbinden.
4. H5/H6 WLAN nur auf Telefon 2 für 15 s ausschalten und wiederherstellen. Telefon 1 darf keine Unterbrechung zeigen.
5. H7 Vorschau auf einem Gerät ausschalten. Zusätzlich den Widerruf nur dieses Empfängers mit geeigneter Testprovisionierung überprüfen. Der andere Empfänger bleibt versorgt.
6. H8 Nachlauf abwarten und beide Berichte separat sichern. Einzel- und Doppelbetrieb auf CPU und Speicher vergleichen. Für L beide trennen und E1/E2 mit einem Telefon wiederholen.

## 9. L – Ressourcen und Dauerlauf

Erst nach stabiler Kurzprüfung. Für vergleichbare Läufe gleiche Helligkeit, WLAN-Bedingungen und Ereignisfolge verwenden. Terminal 3 bei Bedarf mit Strg+C freigeben. Falls es neu geöffnet wurde, die Definitionen in 1.5 erneut ausführen, ohne die letzte Zeile.

**Terminal 3** – vor Beginn der Messung.

```bash
df -h "$HOME"
free -h
if command -v vcgencmd >/dev/null; then
  vcgencmd measure_temp
  vcgencmd get_throttled
fi
messung469 dauer 120 30 --pss
```

**Terminal 2** – Markierungen jeweils zum Beginn der Phase setzen.

| Minute | Markierung | Ablauf |
|---|---|---|
| 0–15 | `marktest "L1 Bereitschaft"` | 15 min Ruhe |
| 15–45 | `marktest "L2 Ereignisse"` | 30 min regelmäßige Reize mit vollständigem Nachlauf |
| 45–60 | `marktest "L3 Lang"` | 15 min verlängerte Fenster |
| 60–120 | `marktest "L4 Gemischt"` | 60 min Mischbetrieb einschließlich F5 |

**L5** separat acht Stunden beaufsichtigt testen. Terminal 2 mit `marktest "L5 Start"` markieren und in **Terminal 3** starten.

```bash
messung469 achtstunden 480 30 --pss
```

Danach in **Terminal 2** ausführen.

```bash
marktest "L Ende"
{
  date --iso-8601=seconds
  free -h
  if command -v vcgencmd >/dev/null; then
    vcgencmd measure_temp
    vcgencmd get_throttled
  fi
  grep -H . /sys/class/net/wlan0/statistics/{rx,tx}_bytes
} > "$OUT/ressourcen-ende.txt"
```

Je Phase Median, Spitze und Trend von CPU, RSS/PSS, Swap, Temperatur, PID und Neustarts bestimmen. 100 % CPU entspricht einem Kern, Temperatur in Milligrad Celsius. Leere Felder sind unbekannt. Die ersten und letzten zehn Ruheminuten vergleichen. Auf Android Akkustand, Temperatur, CPU, Speicher und WLAN-Verkehr je Gerät erfassen. Für reale Energieaufnahme extern messen. Bei Engpässen die betreffenden Funktionen vor weiterer C-Portierung profilieren. Dauerencoder bleiben ein separater Vergleichsversuch.

## 10. Rückbau und Ergebnisarchiv

Auch nach einem abgebrochenen Test durchführen. Vor dem Stoppen des Pi das Ende markieren, Android-Vorschau beenden, Medienbericht exportieren und Überwachung trennen. Im Notfall zuerst Media stoppen. Der Modus bleibt sonst bis zum Rückbau oder Neustart konfiguriert.

**Terminal 2**

```bash
marktest "Ende vor Android-Trennung und Rückbau"
```

Nach dem Export und der Trennung ausführen.

```bash
cd ~/child-client
sudo systemctl stop babycam-media.service
sudo bash scripts/i45_mode.sh locked
sudo systemctl show babycam-media -p RestrictAddressFamilies -p ActiveState
sudo systemctl show babycam-{core,media,control@babycam}.service \
  -p Id -p ActiveState -p NRestarts -p MainPID | tee "$OUT/status.log"
marktest "Rückbau A1 wiederholen"
```

A1 ohne App wiederholen. `LOCKED`, keine aktive Medienfreigabe, alle drei Dienste aktiv. Bei Abweichung Mediendienst stoppen und Fehler dokumentieren. Terminal 1 und Terminal 3 mit Strg+C beenden, sofern noch aktiv.

**Terminal 2** – Journal sichern. Auch wenn der Live-Mitschnitt durch SSH-Verlust unvollständig ist, erfasst die Abfrage den aktuellen Boot seit Testbeginn, soweit das Journal noch vorliegt.

```bash
journal469 > "$OUT/journal-complete.log"
grep -Ei 'error|warning|failed|fault|overflow|stale|timeout|appsrc_full|capacity|alarm|exception|traceback' \
  "$OUT/journal-complete.log" > "$OUT/errors.log" || true
grep -Ei 'i45_|i46|request_idr|fragment|encoder|opus|h264|webrtc|dtls|rtp' \
  "$OUT/journal-complete.log" > "$OUT/media.log" || true
grep -Ei 'i46 (event|grant|revoke|verified_idr|first_submit|closed)|i46_alarm|pcm_queue_overflow|opus_appsrc_full' \
  "$OUT/journal-complete.log" > "$OUT/fenster.log" || true
wc -l "$OUT"/*.log
nano "$OUT/notizen.txt"
```

In die Notizen App-Version, Commit, Geräte, Testfall, PASS/FAIL/OFFEN, Uhrzeit, Bild/Ton, Aussetzer, Alarm und Wiederverbindung eintragen. In nano mit Strg+O, Enter und Strg+X speichern. Leere Trefferlisten allein sind kein Erfolg. Vor dem Archivieren Dateien auf vertrauliche Angaben prüfen. Keine Konfiguration, Schlüssel, Sitzungsdateien oder Aufnahmen aufnehmen.

```bash
ls -lh "$OUT"
ARCHIV="$OUT.tar.gz"
tar -czf "$ARCHIV" -C "$HOME" "$(basename "$OUT")" &&
tar -tzf "$ARCHIV" &&
ls -lh "$ARCHIV"
```

Das ausgegebene Archiv und den Android-Gesamtexport für die durchgeführten Fälle zur Auswertung bereitstellen. Fehler beim absichtlichen Beenden von ungeplanten Abbrüchen getrennt bewerten.

**Bei Verlust von Terminal 2** – zum sicheren Rückbau zuerst direkt `cd ~/child-client && sudo bash scripts/i45_mode.sh locked` ausführen. Für die Sicherung `OUT=$(cat "$HOME/.babycam-i469-aktuell")` setzen und nur die Funktionsdefinitionen aus 1.3 erneut laden. Keinen neuen Ordner und keine neue Startzeit anlegen.

## Anhang – Softwaretests und Medienpfad

Optional im Projekt-Checkout mit installierten Entwicklungsabhängigkeiten. Die Hardwareprüfung bleibt separat. Der native Test lane_load blockiert beide Worker nach der Entnahme für 50, 100, 150, 200, 250, 350 und 500 ms und widerruft unter Last. Der synthetische GStreamer-Test prüft die PCM-Entnahme bei 120 ms verzögerter Abholung, zwei A/V-Fenster auf derselben ICE/DTLS-Verbindung und gesperrte Einspeisungen. Er prüft keine physische Wiedergabe.

```bash
git rev-parse HEAD
(
  cd child-client || exit 1
  python3 -m pytest tests/test_i4612.py tests/test_i4611.py tests/test_i4610.py tests/test_i469.py tests/test_standby.py tests/test_i45.py tests/test_event_native.py &&
  build=$(mktemp -d) &&
  bash scripts/build_native.sh "$build" ON &&
  ctest --test-dir "$build" --output-on-failure &&
  PYTHONPATH=src python3 scripts/test_native_audio.py "$build/libbabycam_gate.so"
)
(cd mobile-app/android && gradle --no-daemon :app:testDebugUnitTest :app:lintDebug :app:assembleDebug)
```

## Verarbeitung auf dem Kinderclient

| Bereich | Python vor I4.5.7 | Native Arbeit und Änderungen |
|---|---|---|
| Kamera | Picamera2 konfigurieren, Aufträge, Zeitstempel, Bilder zur Analyse auswählen | libcamera, ISP, Kameratreiber |
| Analyse | Bewegung und Geräusch auswerten, Fenster, Schwellwerte, Entprellung, Ereignisse und Nachlauf | NumPy-Rechenkerne, native PCM-Bereitstellung |
| H.264 | Encoder starten und stoppen, Output-Callback je Access Unit, Schlüsselbild- und NAL-Prüfung, SPS/PPS und Profil, Zeitbasis | Hardwareencoder. I4.5.7 trennt Abmeldung beim Kameraeigentümer und blockierenden Abbau. Neustart erst nach bestätigtem Stopp |
| Audio | Quelle und Worker steuern, Blöcke zuordnen, Zeitstempel und Dauer, Opus-Pakete validieren | ALSA, PCM-Ring, Konvertierung, Opus und native Übergabe. Kurze begrenzte Wiederholung bei vollem Opus-Eingang |
| Übergabe | Warteschlangen, Token, Alter und Generation, Zeitachse, Kapazitätskontrolle und Fehlerbehandlung | I4.6.12 verwaltet Slots, Zeitgrenzen, Sequenzen und Belegung nativ. Python hält unveränderliche Medienobjekte bis zur Entnahme. Videokopie in GstBuffer nativ. Begrenztes Warten beim Videoanlauf, keine Verlängerung der Altersgrenzen |
| RTP | Vorher Python-Probes für Fragmentdiagnose | Payloader, Gate und Fragmentmessung in C im I4.5-Ereignispfad. Keine Python-Rückrufe pro RTP-Fragment. Separates D10c-Vergleichsprofil bleibt erhalten |
| Transport | Pipeline, lokale Kandidaten, SDP-Prüfung, Signalisierung, Freigaben, Watchdogs, Fehlerberichte | GStreamer, ICE, DTLS und SRTP. I4.6 prüft die Freigabe in Python. Native Worker übernehmen Warteschlange und appsrc je Empfänger und Spur. RTP-Prüfung in C |

Die Hotspots auf AU-Ebene bleiben messbar. Bei Ressourcenproblemen im
Dauertest zuerst Verteilung, Zeitstempelprüfung und H.264-Analyse profilieren
und gezielt nach C verlagern. Android verwendet Kotlin und natives WebRTC.
