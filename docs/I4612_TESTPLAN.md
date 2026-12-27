# I4.6.12 auf dem Zero 2 W und Android testen

Stand 27.12.2026 · Labor ohne Kind · Geräteabnahme offen

Dieser Plan beschreibt die lokale Installation oder Aktualisierung des Kinderclients und das Update der gekoppelten Android-App. Die vorhandene Identität, Server 1 und die WLAN-Zuordnung bleiben erhalten. Für ein unprovisioniertes Gerät ist zuerst die Laboreinrichtung erforderlich.

| Komponente | Sollstand |
|---|---|
| Git-Tag | `android-v0.2.8` auf `4fb983dcc5591410af92761517cfeefcddb6b054` |
| Pi | Raspberry Pi OS Trixie arm64, Picamera2 0.3.39, Paket `0.2.1.dev3`, Build `I4.6.12-1` |
| Telefon | Android 0.2.8, Versionscode 40, bestehende Laboridentität |
| Medien | I4.6 Bereitschaft, 1920 × 1080, 25 Bilder/s, H.264 mit 3 Mbit/s, Opus |

**Erster Durchlauf:** 1–5, dann 8. Dafür nach der Installation etwa 40 Minuten einplanen. Bei Erfolg für die vollständige Prüfung vor 8 zusätzlich 6 und 7 durchführen. Pro Fall PASS, FAIL oder OFFEN protokollieren. Ein selbst behobener Aussetzer bleibt ein Fehler der durchgehenden Wiedergabe.

**Sofortabbruch bei Medien ohne Freigabe, falschem Empfänger oder ausbleibender Sperre.** Auf dem Pi sofort folgenden Befehl ausführen, Android trennen, den Dienst gestoppt lassen und nur die Sicherung aus 8 durchführen. Keine weiteren Freigaben erteilen.

```bash
sudo systemctl stop babycam-media.service
```

## 1. Android aktualisieren

1. Vorschau beenden, Überwachung trennen und den bisherigen Diagnoseverlauf exportieren. Keine App-Daten löschen.
2. In Obtainium die vorhandene App auf **0.2.8** aktualisieren. Alternativ aus dem [Release android-v0.2.8](https://github.com/mmue90/better-baby-cam/releases/tag/android-v0.2.8) die Datei `better-baby-cam-lab-0.2.8.apk` als Update über die vorhandene Installation installieren. Bei Signaturkonflikt anhalten. Die alte App und ihre Identität behalten.
3. Version in der App-Info prüfen. Server 1 und Identität müssen noch vorhanden sein. Noch nicht verbinden. Benachrichtigungen zulassen, Medienlautstärke auf 30–50 % stellen, Rückkopplung durch Abstand vermeiden. Aktuelle WLAN-IPv4 des Telefons notieren.

Optional für die manuelle APK unter Windows im Downloadordner per PowerShell prüfen. Bei Abweichung die Datei nicht installieren.

```powershell
$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath .\better-baby-cam-lab-0.2.8.apk).Hash
if ($hash -ne 'e83108847e22e72a2b6fbef57915d94a95fdd0c6d7db36d2d9ad290db551a4e5') { throw 'Falsche APK' }
Write-Output 'SHA-256 stimmt mit dem Release überein'
```

## 2. Kinderclient lokal installieren oder aktualisieren

### 2.1 Ordner wie gewohnt übertragen

Android trennen. Den vollständigen Ordner `child-client` aus dem [Quellstand zu Android 0.2.8](https://github.com/mmue90/better-baby-cam/tree/4fb983dcc5591410af92761517cfeefcddb6b054/child-client) mit deinem üblichen Kopierprogramm nach `/home/babycam/` übertragen. Wenn der Ordner schon auf dem Pi aktualisiert wurde, direkt zur Prüfung gehen.

- Die Datei `pyproject.toml` muss direkt unter `~/child-client/` liegen. Beim Kopieren in einen bestehenden Ordner eine doppelte Ebene `child-client/child-client/` vermeiden.
- Eigene Änderungen vor dem Überschreiben separat sichern. Linux-Zeilenenden beibehalten. Die Geräteidentität unter `~/babycam-a3b/` unverändert lassen.
- Alle folgenden Installationsbefehle direkt auf dem Pi als `babycam` in Bash ausführen. Terminal 1 bleibt das Steuerterminal, Terminal 2 zeigt später das Journal und Terminal 3 ist für Notstopp und Langzeitmessung vorgesehen. Für die Paketquellen braucht der Pi Internetzugang.

**Terminal 1 – übertragenen Ordner prüfen**

```bash
(
  set -e
  cd "$HOME/child-client"
  pwd
  test "$(dpkg --print-architecture)" = arm64
  . /etc/os-release
  test "$VERSION_CODENAME" = trixie
  grep -Fx 'version = "0.2.1.dev3"' pyproject.toml
  grep -F 'I4.6.12-1' native/src/encoded_queue.c
  grep -F 'bc_lane_enqueue' native/src/standby.c
  ls scripts/{local_services.sh,install.sh,i45_mode.sh,verify_install.py,i45_sample.py}
  ls src/babycam/media/standby.py native/CMakeLists.txt systemd/babycam-media.service
  df -h "$HOME" /
  echo "Quellstand I4.6.12 gefunden"
)
```

Nur bei der Abschlussmeldung und ausreichend freiem Speicher fortfahren. Danach **genau einen** der beiden folgenden Blöcke ausführen.

### 2.2a Update auf deinem bereits eingerichteten Pi

Das erste Kommando nach dem Verzeichniswechsel beendet einen aktiven Labormodus. Danach werden Control, Core und Media angehalten. Das Update baut die nativen Bibliotheken neu, installiert das Python-Paket und prüft die Installation unter dem Dienstkonto. Die vorhandene Konfiguration unter `/etc/babycam/config.yaml` bleibt erhalten.

```bash
cd ~/child-client &&
sudo bash scripts/i45_mode.sh locked &&
sudo systemctl stop babycam-control@babycam.service &&
sudo bash scripts/local_services.sh stop &&
sudo bash scripts/local_services.sh update &&
echo "Update abgeschlossen – weiter mit 2.3"
```

### 2.2b Erstinstallation der Software auf einem Pi ohne installierte Dienste

Nur für eine Erstinstallation. Hier entfallen die Befehle zum Stoppen der Dienste.

```bash
cd ~/child-client &&
sudo bash scripts/local_services.sh install &&
echo "Installation abgeschlossen – weiter mit 2.3"
```

Beide Varianten verwenden die Dateien aus dem übertragenen Ordner. Bei einem Fehler anhalten und die Ausgabe sichern. Kein zusätzlicher manueller pip-Aufruf. Die Softwareinstallation erzeugt keine Laboridentität. Falls die Serverkonfiguration fehlt, vor dem Start Server 1 und die Android-Identität provisionieren.

### 2.3 Dienstkonto prüfen und gesperrt starten

Nach **Update oder Erstinstallation** denselben Block ausführen. Die Control-Prüfung benötigt die vorhandenen Zertifikate von Server 1.

```bash
cd ~/child-client &&
sudo -u babycam-svc /opt/babycam/venv/bin/python -I /opt/babycam/control/verify_install.py --service &&
test -r "$HOME/babycam-a3b/server-1/config.json" &&
sudo bash scripts/local_services.sh check-control &&
sudo bash scripts/i45_mode.sh locked &&
echo "Gesperrter Start abgeschlossen"
```

Nur nach erfolgreichem Abschluss weitergehen. Falls die Ausgabe nach der Installationsprüfung endet, zuerst die Konfiguration von Server 1 prüfen.

### 2.4 Pi – Version, Berechtigungen und Dienste prüfen

```bash
cd ~/child-client
sudo -u babycam-svc /opt/babycam/venv/bin/python -I - <<'PY'
from importlib.metadata import version
from babycam.media import standby
from picamera2.encoders import H264Encoder
print(standby.__file__)
print("Paket", version("better-baby-cam-child"), "Picamera2", version("picamera2"))
assert version("better-baby-cam-child") == "0.2.1.dev3"
assert version("picamera2") == "0.3.39"
assert callable(getattr(H264Encoder, "force_key_frame", None))
print("Import und IDR-Anforderung OK")
PY
sudo systemctl show babycam-{core,media,control@babycam}.service -p Id -p ActiveState -p MainPID -p NRestarts
sudo journalctl -b -u babycam-core -u babycam-media --no-pager | grep 'build=' | tail -4
```

**Freigabe für den Test** nur bei `Installation OK`, Paketpfad unter `/opt/babycam/venv`, drei aktiven Diensten mit PID und der aktuellen Buildkennung bei Core und Media. `force_key_frame` genügt. `request_key_frame` darf fehlen.

## 3. Protokollierung und Sperrprüfung

### Terminal 1 – einmal pro Testdurchlauf

```bash
cd ~/child-client
umask 077
OUT=$(mktemp -d "$HOME/babycam-I4612-XXXXXXXX")
echo "$OUT" > "$HOME/.i4612-aktuell"
date --iso-8601=seconds > "$OUT/start.txt"
mark() {
  printf '%s uptime=%s %s\n' "$(date --iso-8601=seconds)" "$(cut -d' ' -f1 /proc/uptime)" "$*" | tee -a "$OUT/tests.log"
}
journal() {
  sudo journalctl -b --since "$(cat "$OUT/start.txt")" -o short-monotonic --no-pager \
    -u babycam-core -u babycam-media -u babycam-control@babycam
}
modus() {
  mark "Modus $1"
  sudo bash scripts/i45_mode.sh "$@" &&
  sudo systemctl is-active babycam-core babycam-media babycam-control@babycam
}
read -rp 'Telefon-WLAN-IPv4: ' PHONE
VIEWER=$(python3 - <<'PY'
import json
from pathlib import Path
clients = json.loads((Path.home() / "babycam-a3b/server-1/config.json").read_text())["allowed_clients"]
if len(clients) == 1:
    print(clients[0]["client_id"])
PY
)
if [[ -z "$VIEWER" ]]; then read -rp 'Passende provisionierte Client-UUID: ' VIEWER; fi
mark "Start I4.6.12"
iw dev wlan0 get power_save | tee "$OUT/wlan-start.txt"
pgrep -af '[i]45_sample.py' || echo 'Kein Messprozess'
```

Bei laufendem Alt-Sampler diesen im ursprünglichen Terminal mit Strg+C beenden. Energiesparmodus, Standort, Beleuchtung und WLAN während des Vergleichs konstant halten.

### Terminal 2 – bis Abschnitt 8 laufen lassen

```bash
OUT=$(cat "$HOME/.i4612-aktuell")
sudo journalctl -b -f --since "$(cat "$OUT/start.txt")" -o short-monotonic \
  -u babycam-core -u babycam-media -u babycam-control@babycam
```

### A – Freigabe gesperrt

In Terminal 1 `mark "A ohne Telefon"` ausführen. Fünf Sekunden bewegen und mindestens 35 Sekunden ruhig bleiben. Dann in Android „Kinderclient verbinden · Dauerbetrieb“ und Server 1 wählen. Vorschau ausgeschaltet lassen. `mark "A mit Telefon"` ausführen und außerhalb des Bildes kurz sprechen.

**Soll:** Bewegung und Geräusch werden gemeldet. Während des Ereignisses darf ein angemeldetes Telefon als CANDIDATE erscheinen. In beiden Fällen bleiben Encoder und Ausgabe gesperrt. Kein Bild und kein Ton. Nach dem letzten Reiz HOLD und anschließend IDLE abwarten. Android trennen.

## 4. Bereitschaft und erster Medienstart ohne Sampler

**Terminal 1**

```bash
modus standby "$PHONE" "$VIEWER" --confirm-real-media
sleep 5
journal | grep -E 'i46_listener|build=|video_bps=|MONITORING' | tail -10
```

Erwartet werden drei aktive Dienste, `Modus webrtc aktiv, I4.6=1`, `i46_listener=ready` und 3000000 bit/s. Bei fehlender Bereitschaft warten und die Journalabfrage wiederholen. Keine parallele I4.5-Sitzung und kein `--trace` im Standby.

1. **B1** Android erneut verbinden. Vorschau aus lassen, fünf Sekunden bewegen. Ereignismeldung, aber keine Wiedergabe. Vollständiges IDLE abwarten.
2. **B2** „I4.5 / I4.6 · Ereignisvorschau aktivieren“ und „I4.6 · Bereitschaft“ wählen. App im Vordergrund lassen. Erst bei „Bereit · ICE/DTLS verbunden · Medien gesperrt“ den folgenden Block starten. Zwei Minuten ruhig bleiben.

```bash
mark "B2 Bereitschaft"
journal | grep 'i46 run=.*counters=' | tail -2
sleep 120
journal | grep 'i46 run=.*counters=' | tail -2
```

Bei gleichem run dürfen die ersten zwei Zähler je Spur in Ruhe nicht wachsen. ICE, DTLS und RTCP dürfen aktiv bleiben. Bei unbeabsichtigtem Reiz nach IDLE wiederholen.

3. **B3** Mit `mark "B3 Kaltstart"` markieren. Ein Testobjekt 15 Sekunden bewegen und mehrmals sprechen. Erstes Bild, Ton und mögliche Verzögerung notieren. 35 Sekunden Ruhe. Einmal nur sprechen, danach nur bewegen, jeweils bis IDLE warten. Bei jedem Ereignis frisches Bild und Ton, anschließend gesperrte Vorschau. Auf dieselbe run-Nummer und steigende Fenster achten.
4. **B4** Mit `mark "B4 Nachlauf"` markieren. 90 Sekunden bewegen, dabei nach 15, 35 und 60 Sekunden für 2, 5 und 10 Sekunden pausieren. Nach der letzten Bewegung 20 Sekunden warten, dann außerhalb des Bildes sprechen. Mindestens 35 Sekunden Ruhe. Bis zum regulären Ende muss dasselbe Fenster ohne Schwarzbild und Tonausfall bestehen bleiben.

```bash
journal | grep -E 'i46 (grant|verified_idr|first_submit|closed|revoke)|h264_native_start|i4612 source|MEDIA_UNHEALTHY' | tail -40
mark "B Befund hier eintragen"
```

Bei Ausfällen Uhrzeit und getrennt Bild, Ton und Alarm dokumentieren. Mit `mark "Schwarzbild Beginn"` und `mark "Bild wieder da"` die Zeiten markieren. Ein bestätigter IDR belegt noch keine sichtbare Wiedergabe.

## 5. Messvergleich M0 bis M3

Die frühere Messung fiel zeitlich mit 54 von 55 Überläufen zusammen. Dieser Versuch prüft, ob Störungen mit der Messmethode wechseln. Je Lauf drei Ereignisse, dieselbe Verbindung und mindestens 40 Sekunden Ruhe nach jedem Reiz. **Keinen zweiten Sampler starten.** Die Funktion führt den Sampler in Terminal 1 im Hintergrund aus und wartet am Ende auf ihn.

### Terminal 1 – Funktion einmal definieren

```bash
vergleich() (
  set -euo pipefail
  fall=$1
  case "$fall" in
    M0) option=() ;;
    M1|M3) option=() ;;
    M2) option=(--legacy) ;;
    *) echo "Nur M0 bis M3"; exit 2 ;;
  esac
  if pgrep -af '[i]45_sample.py'; then echo 'Laufenden Sampler zuerst beenden'; exit 1; fi
  sudo -v
  datei="$OUT/$fall-$(date +%s)"
  iw dev wlan0 get power_save > "$datei-wlan.txt"
  mark "$fall Start"
  if [[ "$fall" != M0 ]]; then
    sudo -n python3 scripts/i45_sample.py --minutes 6 --interval 5 "${option[@]}" > "$datei.csv" &
    pid=$!
  fi
  sleep 10
  if [[ "$fall" != M0 ]]; then kill -0 "$pid"; fi
  for nr in 1 2 3; do
    mark "$fall Fenster $nr JETZT bewegen und alle 5 s sprechen"
    sleep 60
    mark "$fall Fenster $nr JETZT still und leise bleiben"
    sleep 40
    if [[ "$nr" != 3 ]]; then
      read -rp 'IDLE und gesperrt? j zum Fortsetzen: ' ok
      [[ "$ok" == j ]] || { mark "$fall abgebrochen"; exit 1; }
    fi
  done
  mark "$fall Reize beendet"
  if [[ "$fall" != M0 ]]; then
    wait "$pid"
    wc -l "$datei.csv"
  fi
  mark "$fall Ende"
)
```

Jeden Befehl einzeln ausführen. Erst im gesperrten IDLE starten. Die beiden Rückfragen innerhalb von jeweils zehn Sekunden beantworten, sofern IDLE erreicht ist. Bei Abbruch kann die Messung noch bis zum Ablauf der sechs Minuten laufen. Vor dem nächsten Versuch `pgrep -af '[i]45_sample.py'` prüfen. Bei fehlender Sperre gilt der Sofortabbruch.

| Reihenfolge | Befehl | Vergleich |
|---|---|---|
| 1 | `vergleich M0` | Referenz ohne Sampler, keine CSV erwartet |
| 2 | `vergleich M1` | Neue Messung alle fünf Sekunden |
| 3 | `vergleich M2` | Alte Messung alle fünf Sekunden, mögliche Zusatzlast |
| 4 | `vergleich M3` | Neue Messung erneut unter denselben Bedingungen |

Zwischen den Läufen in Terminal 1 jeweils die Beobachtung ergänzen, etwa `mark "M1 Fenster 2 FAIL Bild schwarz 2 s, Ton durchgehend"`. Falls ein Lauf abbricht, Fehler sichern und nach Wiederherstellung mit derselben Kennung neu starten. Die Zeit im Dateinamen trennt die Versuche. Kein absichtlicher Verbindungswechsel während M0–M3.

### Auswertung am Pi

```bash
journal > "$OUT/vergleich.log"
grep -E 'runtime_queue_overflow|path_reset|i4611 (fault|restart|watch)|i4612 source|signal_end|MEDIA_UNHEALTHY' "$OUT/vergleich.log" | tail -50
python3 - "$OUT" <<'PY'
import csv, statistics, sys
from pathlib import Path
for label in ("M1", "M2", "M3"):
    files = sorted(Path(sys.argv[1]).glob(label + "-*.csv"))
    if not files:
        print(label, "OFFEN – Datei fehlt")
    for path in files:
        with path.open() as f:
            rows = [r for r in csv.DictReader(f) if r["unit"] == "babycam-media"]
        valid = [r for r in rows if r["pid"] and r["mode"] != "rediscover"]
        print(path.name, "gültige Messungen", len(valid), "von 73")
        if len(valid) != 73:
            print("Messlücke oder Prozesswechsel prüfen")
        if valid:
            times = [float(r["sample_ms"]) for r in valid]
            print("Mittel/max ms", round(statistics.mean(times), 2), max(times),
                  "Sampler-CPU %", valid[-1]["sampler_pct"],
                  "PIDs", sorted({r["pid"] for r in valid}))
PY
```

- **M0, M1, M3** je drei Fenster, keine Überläufe, ungeplanten Neustarts, Verbindungsabbrüche, Schwarzbilder oder Tonausfälle. Wiederhergestellte Störungen als FAIL dokumentieren. M2 gesondert bewerten.
- **Messziel** für M1 und M3 im Mittel unter 10 ms pro Messrunde und unter 1 % eines CPU-Kerns für den Sampler. Diese Werte sind Prüfziele. Im Altmodus fehlen in der Sampler-CPU die externen Prozesse. Die neue Messung erfasst den Hauptprozess, die alte die Dienstgruppe. Fehlende WLAN-Werte bleiben unbekannt.
- **Zeitbezug** für Überläufe die Pi-Journalzeit mit `mono_s` der Medienzeile vergleichen. Bei H.264 ist `mono_ns` der Start, bei ALSA das Ende des Leseversuchs. `elapsed_ms` beachten. Zwischen Android und Pi über run und window zuordnen. Die absoluten monotonen Uhren sind verschieden.

Für den ersten Durchlauf jetzt zu Abschnitt 8. Nur nach stabiler Referenz die Fehlerprüfungen beginnen.

## 6. Fehler und Wiederanlauf

Für jeden Fall ein neues Ereignis auslösen. Sperre, Warnung, Alarm, Wiederanmeldung und erstes frisches Bild mit Ton separat markieren. Nach jedem Fall auf MONITORING und gesperrte Bereitschaft warten. Falls die Vorschau beendet wurde, neu aktivieren. Vor dem nächsten Fall ein neues Ereignis vollständig prüfen.

| Fall | Durchführung in Terminal 1 und am Telefon | Erwartung |
|---|---|---|
| F1 | `mark "F1 Vorschau aus"`, nur die Vorschau beenden, nach 10 s erneut aktivieren | Status bleibt verbunden, keine alten Inhalte |
| F2 | `mark "F2 WLAN aus"`, nur Telefon-WLAN für 15 s aus- und wieder einschalten | Medien gesperrt, Warnung ab 4 s und Alarm ab 6 s seit letztem Fortschritt prüfen, automatische Wiederanmeldung |
| F3 | `mark "F3 Fokus"`, Benachrichtigungsleiste öffnen, danach getrennt Home und Displaysperre testen | Keine unberechtigte Ausgabe, nach Home oder Sperre Vorschau ausdrücklich neu aktivieren |
| F4 | `mark "F4 Nutzerstopp"`, Überwachung absichtlich trennen, 30 Sekunden warten und wieder verbinden | Im Export Nutzerstopp und Ende der Diagnose. In der Pause keine neuen Messungen |
| F5 | Während des Nachlaufs den folgenden Control-Test durchführen, dann in Ruhe wiederholen | Alte Sitzung gesperrt, Wiederanmeldung mit neuer Freigabe |
| F6 | Bei laufendem Ereignis den Media-Test durchführen | Sensor- oder Medienstörung, keine Meldung über einen simulierten Fehler. Nach Wiederanlauf neue Medien prüfen |

Bei geänderter Telefon-IP Android trennen, `read -rp 'Neue Telefon-IP: ' PHONE` und `modus standby "$PHONE" "$VIEWER" --confirm-real-media` ausführen. Anschließend wie in Abschnitt 4 verbinden.

**F5 – Terminal 1.** Erst nach beobachteter Sperre den Wiederanlauf bestätigen. Bei fehlender Sperre mit Strg+C abbrechen und sofort den Mediendienst stoppen.

```bash
mark "F5 Control 10 s"
sudo systemctl stop babycam-control@babycam.service &&
sleep 10 &&
read -rp 'Medien gesperrt? Nur j startet den Dienst: ' ok &&
[[ "$ok" == j ]] &&
sudo systemctl start babycam-control@babycam.service &&
sleep 3 &&
sudo systemctl is-active babycam-control@babycam.service
```

**F6 – Terminal 1**

```bash
mark "F6 Media 20 s"
sudo systemctl stop babycam-media.service &&
sleep 20 &&
read -rp 'Medien gesperrt? Nur j startet den Dienst: ' ok &&
[[ "$ok" == j ]] &&
sudo systemctl start babycam-media.service &&
sleep 3 &&
sudo systemctl is-active babycam-media.service
```

Bei Startfehler den Versuch beenden und mit `sudo systemctl --no-pager status babycam-media babycam-core babycam-control@babycam` die Ursache prüfen. Keine Hardware im Betrieb abziehen. Ein Media-Stopp prüft keinen isolierten Spurausfall.

## 7. Erweiterte Prüfung

**Dauerbetrieb.** In Terminal 3 starten. Die optionale PSS-Messung erfolgt höchstens einmal pro Minute.

```bash
cd ~/child-client
OUT=$(cat "$HOME/.i4612-aktuell")
sudo python3 scripts/i45_sample.py --minutes 120 --interval 30 --pss > "$OUT/dauer-$(date +%s).csv"
```

In Terminal 1 mit `mark "D Start"` beginnen. 30 Minuten Bereitschaft, dann 15 Minuten durchgehend bewegen und sprechen. Danach 75 Minuten kurze Ereignisse mit vollständigem Nachlauf. Auf Speichertrend, Swap, Temperatur, Bild, Ton und Neustarts achten. Anschließend separat 100 Wechsel prüfen. Jeweils fünf Sekunden bewegen, mindestens 35 Sekunden und bis IDLE warten. Alle zehn Versuche mit `mark "Z 10 von 100"` und angepasster Zahl protokollieren. Für die Latenz ab Ereignis, Freigabe, verified_idr, Android decoded_ms, render_ms und audio=true getrennt erfassen. Softwarezeiten ersetzen keine physische Latenzmessung.

**Zwei Empfänger.** Nur mit zwei unabhängig provisionierten Identitäten. Beide Telefone vorher trennen.

```bash
read -rp 'Zweite Telefon-IPv4: ' PHONE2
read -rp 'Zweite Client-UUID: ' VIEWER2
modus standby "$PHONE,$PHONE2" "$VIEWER,$VIEWER2" --confirm-real-media
mark "H Zwei Empfänger"
```

Beide in Bereitschaft verbinden. Zunächst Ruhe, dann Bild und Ton auf beiden prüfen. Jeweils ein Gerät trennen und erneut verbinden, dann dessen WLAN kurz unterbrechen. Das andere muss durchgehend weiterlaufen. Je Gerät getrennt exportieren. Ohne zweiten Empfänger OFFEN eintragen.

**Vergleich der anderen Profile.** Vor jedem Moduswechsel Android trennen. Jeweils erst nach erfolgreichem Dienststart neu verbinden. Die Befehle einzeln ausführen.

| Befehl | Prüfung |
|---|---|
| `modus discard` | Vorschau aus, dreimal bewegen und sprechen, jeweils IDLE abwarten. Encoder arbeiten ohne Medienversand. Nach Wechsel zu locked mit `journal \| grep i45_discard` beide Zähler prüfen |
| `modus locked` | Sperrprüfung A wiederholen |
| `modus webrtc "$PHONE" "$VIEWER" --confirm-real-media` | Zuerst Vorschau aus, dann I4.5 aktivieren. Drei kurze Ereignisse, jeweils frische Übertragung mit Ton |
| `modus webrtc "$PHONE" "$VIEWER" --confirm-real-media --trace` | Nur bei I4.5-Problemen wiederholen, Zusatzlast separat bewerten |

Für isolierte Spurfehler und den Entzug einzelner Identitäten ohne geeigneten Prüfaufbau OFFEN eintragen. Das ausführliche [Referenzprogramm mit weiteren Regressionstests](I46_TESTPLAN.md) bleibt erhalten.

## 8. Rückbau und Ergebnisdateien

1. In Terminal 1 `mark "Ende vor Nutzerstopp"` ausführen. Vorschau beenden, Android trennen, anschließend „Gesamtes Medienprotokoll exportieren“. Zusätzlich den Laborbericht sichern. Bei langen Läufen vor der Rotation Zwischenexporte erstellen.
2. In Terminal 2 und 3 noch laufende Anzeigen und Messungen mit Strg+C beenden. Im normalen Fall in Terminal 1 den folgenden Block ausführen. Bei einem Sicherheitsabbruch diesen Startblock überspringen. Nach SSH-Verlust im normalen Fall direkt `cd ~/child-client && sudo bash scripts/i45_mode.sh locked` verwenden.

```bash
cd ~/child-client
modus locked
mark "Rückbau locked"
sudo systemctl show babycam-{core,media,control@babycam}.service -p Id -p ActiveState -p MainPID -p NRestarts
```

Nach dem Rückbau fünf Sekunden bewegen, 35 Sekunden ruhig bleiben. Keine Encoder oder Übertragung. Bei Fehler Mediendienst stoppen.

### Sicherung in Terminal 1, auch nach erneutem SSH-Login

```bash
umask 077
OUT=$(cat "$HOME/.i4612-aktuell")
sudo journalctl -b --since "$(cat "$OUT/start.txt")" -o short-monotonic --no-pager \
  -u babycam-core -u babycam-media -u babycam-control@babycam > "$OUT/journal.log"
grep -Ei 'overflow|failed|fault|timeout|stale|path_reset|signal_end|i4612 source|MEDIA_UNHEALTHY|Traceback' \
  "$OUT/journal.log" > "$OUT/fehler.log" || true
sudo systemctl show babycam-{core,media,control@babycam}.service \
  -p Id -p ActiveState -p MainPID -p NRestarts > "$OUT/dienste.txt"
ls -lh "$OUT"
nano "$OUT/notizen.txt"
```

In die Notizen je Fall PASS/FAIL/OFFEN, Versionen, Uhrzeit, run/window, sichtbare Schwarzphasen, hörbare Lücken, Alarm und Erholungsdauer eintragen. Nano mit Strg+O, Enter und Strg+X verlassen. Journal auf vertrauliche Daten prüfen. Keine Konfiguration, Schlüssel, Sitzungsdateien oder Medienaufnahmen beilegen.

```bash
ARCHIV="$OUT.tar.gz"
tar -czf "$ARCHIV" -C "$HOME" "$(basename "$OUT")" &&
tar -tzf "$ARCHIV" &&
echo "$ARCHIV"
```

**WSL** zum Abholen. Den vollständigen Pfad aus der letzten Ausgabe verwenden.

```bash
read -rp 'Pi-IPv4 oder Hostname: ' PI
read -rp 'Vollständiger Archivpfad auf dem Pi: ' ARCHIV
scp "babycam@$PI:$ARCHIV" .
```

Für die gemeinsame Auswertung Pi-Archiv, Android-Gesamtexport und Laborbericht je Telefon bereitstellen. Im Android-Export die Zeilen mit utc_ms zwischen client_connect und client_disconnect zuordnen. Auf journal_lost, control_tick, control_frame, control_loss, control_stop, ice_recheck, preview_hidden, preview_gap_end und gap achten. Fehlende Daten sind kein Nachweis für störungsfreie Wiedergabe.
