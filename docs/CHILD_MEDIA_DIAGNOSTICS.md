# Diagnose und Abschlussplan der lokalen Medienpfade

Stand 05.12.2026, PR #33, Basis main 83f5811. R09/R10/R20, T07/T08/T17/T19/T22. Recovery-Kernprüfungen A/B bereits bestanden, zwei frühere ALSA-Start-Xruns (mind. 192,931 bzw. 109,972 ms) noch nicht ursächlich geklärt. Keine vollständige Produktabnahme; Audioencoding, Transport, Authentifizierung, Nachtbetrieb, physische Fehler und Empfängeralarm sind weitere Entwicklungsschritte.

## 1. Neue Diagnose

Media mit --lab-recovery --lab-diagnostics. Keine Änderung der IPC-v4-Felder, Freigaben, Watchdog-/Frischegrenzen, Standardstartreihenfolge, VOX-Konfiguration oder Standardpuffer. Die Media-Logs erhalten JSON-Zeilen mit Präfix diagnostics, ausschließlich Metadaten. Keine PCM-/H.264-Dateien. Die Aufzeichnung numerischer Diagnosedaten ist nur im Labor vorgesehen.

- settings: gewählte Startreihenfolge, angeforderte ALSA-Puffergröße, unveränderte Periode 20 ms, 48000 Hz, VOX-Schwelle, Hold und Dauer.
- resources: separater Thread, nominal alle 250 ms in ersten 10 s, danach 1 s. System-CPU über /proc/stat (0–100 %, iowait als idle, alle Kerne), Media-Prozess-CPU über process_time (100 % = ein Kern, >100 % möglich, ohne arecord/Core), RSS des Media-Prozesses, MemAvailable, SwapUsed (KiB), Temperatur thermal_zone0 (Typ am Pi prüfen). Keine CPU-/RAM-Summe der Medienprozesse behaupten. Erste CPU-Differenz bzw. nicht lesbare Werte null. Zeitintervall nicht garantiert, kein Sicherheitsmonitor. Separat vcgencmd get_throttled vor/nach Lauf. Gesamt-CPU erfasst auch arecord/Core. RSS enthält nicht zwingend alle Kamera-/DMA-Puffer; MemAvailable und Swap mitbewerten.
- path: etwa jede Sekunde sowie vor Ersetzen einer beendeten Generation (stage=restart) und nach Cleanup (stage=final). Generation, Phase, Retry-Zähler, Worker-Ende/Cleanup-Nachweis, Fehlergrund. Audio: akzeptierte Analyseblöcke, Zeit bis erster übergebener Block, max. Empfangs-/Fertigstellungsabstand, Clipping-Zähler der akzeptierten Analyse. Video: erstes Callback-Alter seit Health-Erstellung, max. Kameraempfangsabstand und Analysefertigstellungsabstand, Encoderzyklen, Frames letzter Zyklus und Summe je Generation, erstes Frame letzter Zyklus, max. Encoder-PTS- und Empfangsabstand innerhalb der Zyklen über ganze Generation. Keine PTS-Differenz über OFF oder Generationswechsel. Fehlende Messwerte null (einzelne Abstände erst ab mindestens zwei Datenpunkten). Maxima enthalten Startup; keine Histogramme oder exakte physikalische End-to-End-Latenz. Generationswerte nicht mit Zykluswerten addieren. Fehlende Telemetrie nicht als 0 interpretieren. Die Diagnose prüft keine neue Health-Bedingung und erteilt keine Freigabe. Datenlücken bei komplettem Prozessausfall möglich.
- recovery retry_budget_reset: explizite Meldung bei 60 s ununterbrochener gesunder Analyse nach einem Fehler.

Optionen ausschließlich mit --lab-recovery --lab-diagnostics:
`--lab-start-order parallel|audio-first|video-first` (parallel = bisheriges unmittelbar aufeinanderfolgendes Starten, andere Varianten 4 s Abstand zwischen Worker-Starts, keine garantiert abgeschlossene Initialisierung; nur beim initialen Start, IPC-Socket erst nach beiden Starts verfügbar; Testdauer ab erstem Start).
`--lab-audio-buffer-ms 80|160|240` (3840/7680/11520 Frames, 960 Frames pro Periode, angeforderte Werte; ALSA-Aushandlung am Pi prüfen). Gilt für jede Audiogeneration im Lauf. --fatal-errors bleibt gesetzt. Keine automatische Vergrößerung oder Xrun-Unterdrückung. Option ohne Diagnose oder außerhalb Recovery ungültig. Kein Eingriff in GPIO oder YAML-Standardwerte.

## 2. Vorbereitung (D0)

Auf Windows:
```powershell
git fetch origin --prune
git switch feature/child-media-diagnostics
git pull --ff-only
git rev-parse --short HEAD
scp -r child-client babycam@babycam-child-01.local:~/
```
Pi:
```bash
sudo bash ~/child-client/scripts/install.sh
/opt/babycam/venv/bin/babycam-media --check-config
/opt/babycam/venv/bin/babycam-media --help
cat /sys/class/thermal/thermal_zone0/type
vcgencmd get_throttled
free -m
ps -ww -o pid,ppid,args -C arecord
```
Keine anderen Medienlabore/Dienste oder Kamera-/Mikrofonbenutzer parallel; keine Tests am Kind, keine Änderungen an versorgter CSI/I2S-Hardware. Gleiche Versorgung, Aufstellung, Umgebung, OS, VOX -55 dBFS und 30-s-Hold für alle Vergleichsläufe. Revision, Bedingungen (Kaltstart nach Boot vs. Warmstart, ggf. CPU-Last) festhalten. Keine künstliche Last in Basisserie; Vergleich später unter definierter Last separat. Vor weiteren Starts muss vorherige Hardwarebereinigung bestätigt sein. Bei unerwartetem blockiertem Cleanup, OOM, Überhitzung, Spannungsproblem oder Timeout stoppen, nicht blind neu öffnen. Vorläufige Labor-Abbruchmarken: Temperatur >=75 °C, MemAvailable <64 MiB, neue Unterspannungs-/Throttling-Flags oder fortlaufend ansteigender Swap. Manuell beaufsichtigen; Diagnose ist keine automatische Schutzabschaltung.

ALSA-Verifikation bei beendetem Media für jede zu prüfende Puffergröße, jeweils in /dev/null (keine Speicherung):
```bash
for frames in 3840 7680 11520; do
  arecord -D hw:CARD=adau7002,DEV=0 -v --dump-hw-params --fatal-errors \
    --period-size=960 --buffer-size="$frames" -f S32_LE -c 2 -r 48000 \
    -t raw -d 3 /dev/null
done
```
Tatsächliche period_size/buffer_size/Format/Rate prüfen; abweichend ausgehandelte Werte dokumentieren, nicht ungeprüft als gleiche Variante bewerten.

## 3. Startlast-Screening (D1–D3)

D1: isolierter Audio-Referenzlauf (mind. fünfmal 20 s, 80 ms, keine Kamera, zwischen Läufen 3 s Pause):
```bash
mkdir -p ~/babycam-audio-baseline
for i in 1 2 3 4 5; do
  timeout --kill-after=5s 30s /opt/babycam/venv/bin/python \
    ~/child-client/scripts/test_audio.py --device hw:CARD=adau7002,DEV=0 \
    --channel 0 --threshold -55 --duration 20 \
    > "$HOME/babycam-audio-baseline/run-$i.log" 2>&1
  rc=$?
  echo "run=$i exit=$rc"
  # Bei Timeout oder noch belegtem Gerät abbrechen.
  if (( rc > 1 )) || pgrep -x arecord >/dev/null; then break; fi
  sleep 3
done
```
Bei Shell mit set -e den Loop in Bash ohne errexit ausführen. Störgeräusche minimieren. Der isolierte Test liefert Audiopegel, Empfangsabstand und Clipping, keine identische Ressourcenmessung/Recovery; Referenz, kein exakt gleicher Lauf.

D2/D3: automatischer AV-Vergleich (5 Starts pro Variante, jeweils 20 s, beide Prozesse, keine bewussten Ereignisse). Skript erstellt privates Ergebnisverzeichnis im Home, Logs beider Prozesse, results.csv, Settings, get_throttled vor/nach; startet Core sobald Socket existiert, beendet Media regulär, Core-Laufzeit 5 s länger. Core Exit 1 am normalen Media-Ende möglich; vorherige UNKNOWN/Fehler separat prüfen. Media Exit 1 auch nach erfolgreicher Recovery; nicht als fehlerfreier Start zählen. Stoppt Serie bei fehlender Cleanup-Bestätigung oder Exit >1, keine fremden Prozesse beenden. Skript nicht als automatische Hardware-Schutzvorrichtung betrachten.

| Fall | Start | Puffer ms | Wiederholungen |
|---|---|---:|---:|
| D2a | parallel | 80 | 5 |
| D2b | audio-first | 80 | 5 |
| D2c | video-first | 80 | 5 |
| D3a | parallel | 160 | 5 |
| D3b | parallel | 240 | 5 |

Zunächst nur D2a durchführen und Logs prüfen; dann weitere Varianten. Aufruf je Variante:
```bash
bash ~/child-client/scripts/test_startups.sh parallel 80 5 20
bash ~/child-client/scripts/test_startups.sh audio-first 80 5 20
bash ~/child-client/scripts/test_startups.sh video-first 80 5 20
bash ~/child-client/scripts/test_startups.sh parallel 160 5 20
bash ~/child-client/scripts/test_startups.sh parallel 240 5 20
```
Für jeden ausgegebenen Ordner:
```bash
/opt/babycam/venv/bin/python ~/child-client/scripts/summarize_startups.py /home/babycam/babycam-startups.XXXXXXXX
```
Platzhalter durch tatsächlichen Ordner ersetzen. summary.csv und results.csv zusammen mit Logs behalten, z.B. per scp oder tar eines konkreten Testordners übertragen. Keine Medienaufnahmen. Vergleichen: Zahl der Läufe mit Xrun/Recovery, Startzeit bis beide MONITORING, max. Audioempfangs-/Analyseabstand, Clipping, max. CPU/Temperatur/RSS, min. MemAvailable, Swap und vollständiges Cleanup. Xrun-Zahl zählt arecord-Textmeldungen, kein vollständiger Hardware-Xrun-Zähler. Aus Logs Zeitpunkt der beiden Workerstarts, erster Audio-/Kamera-Daten und Fehlermeldungen vergleichen. Nicht allein aus zeitlicher Korrelation Ursache ableiten. Unvollständige Läufe nicht aus Statistik entfernen. Bei keinem Xrun in 5 Wiederholungen ist Ursache nicht ausgeschlossen.

D4: Baseline und beste Variante jeweils mindestens 20 weitere Starts (ggf. 20 s) unter vergleichbaren Bedingungen, abwechselnde Reihenfolge/Temperatur notieren; ausgewählte kombinierte Variante separat validieren. Einzelne Kaltstarts nach Boot getrennt dokumentieren. Auswahl nach Fehlerhäufigkeit und Reserven, nicht nur größerem Puffer. Kleinsten nachweislich stabilen Puffer bevorzugen. Kein Standardwertwechsel ohne Auswertung; 0/20 ist keine Garantie für Ausfallfreiheit.

## 4. Ereignis- und Ressourcenprüfung (D5)

Ausgewählte Startreihenfolge/Puffer zunächst als CLI-Parameter, unveränderte YAML. Ein manueller Lauf wie bisher, privater Socket:
```bash
IPC_DIR=$(mktemp -d /tmp/babycam-diag.XXXXXXXX)
IPC_SOCKET="$IPC_DIR/media.sock"
echo "$IPC_SOCKET"
set -o pipefail
timeout --kill-after=5s 330s /opt/babycam/venv/bin/babycam-media \
  --lab-recovery --lab-diagnostics --ipc-socket "$IPC_SOCKET" --duration 300 \
  2>&1 | tee ~/babycam-diag-events-media.log
echo "Media Exit-Code: $?"
```
Core zweites Terminal mit Pfad aus Terminal 1:
```bash
read -r -p "Socket-Pfad: " IPC_SOCKET
set -o pipefail
timeout --kill-after=5s 340s /opt/babycam/venv/bin/babycam-core \
  --lab-recovery --ipc-socket "$IPC_SOCKET" --duration 310 \
  2>&1 | tee ~/babycam-diag-events-core.log
echo "Core Exit-Code: $?"
```
Media optional --lab-start-order und --lab-audio-buffer-ms gemäß Auswahl. Beide MONITORING, 30 s Ruhe, Bewegung allein, >35 s Ruhe bis OFF, Geräusch allein, >35 s Ruhe, beide Ereignisse, erneut OFF. Im weiteren Verlauf mehrere Encoderzyklen, auch längere ACTIVE-Phase mit Bewegung. VOX-Test separat wie Kalibrierung (-55/-57 als Vergleich), ruhiges Atmen und leichtes Rascheln ohne akustisches Ereignis; leise/normale relevante Lautäußerungen bei dokumentiertem Abstand und wiederholten Phasen. Überlagerung mit Bewegungen separat beurteilen, keine medizinische Atemerkennung. Leise Lautäußerungen bislang nicht zuverlässig erkannt; ggf. Algorithmus-/Einstellungsoptimierung als eigene Aufgabe. Nur Pegel/Status speichern.

Vorläufige Labor-Akzeptanz (keine verbindlichen Produktgrenzen):
- Kein unerwarteter Xrun/Recovery im fehlerfreien Lauf; beide Pfade nach Warmup stabil, keine ungewollte Freigabe bei IPC-Verlust. Media Exit 0, Core-Ende wie oben.
- Analyse etwa 10 Hz, Audio etwa 50 Blöcke/s, Encoder etwa 25 fps bei ACTIVE; Startup/Cleanup aus Ratenfenster ausschließen. Alle gesunden Pfade mit weiterlaufenden Zählern.
- Bestehende Health-Grenzen unverändert (Audio 1 s, Kamera 2 s, Bewegungsanalyse 350 ms, aktiver Encoder 1 s, PTS <=120 ms); Diagnoseziel stabile PTS nahe 40 ms, keine unerwarteten Lücken/Resets. Keine Einzelereignis-Latenz aus bloßen Zustandslogs behaupten; lokaler Encoderstart <1 s als Laborziel, kein Netzlatenznachweis.
- Provisorisch MemAvailable >=80 MiB (vorherige Ressourcenreserve), kein OOM oder anhaltender Swap-Anstieg, keine neuen Throttling-/Unterspannungsflags, Temperatur möglichst <70 °C. CPU-Spitzen und Reserven berichten, kein ungemessener Maximalwert als bestanden. Nur beaufsichtigter Labortest.

## 5. Noch offene Recovery- und IPC-Randfälle (D6)

Bereits A/B aus OFF/ACTIVE bestanden; keine vollständige Wiederholung erforderlich, aber ausgewählte Konfiguration gezielt regressionsprüfen. Je Szenario frischer Socket und Prozess, Diagnose aktiv, Dauer genügend lang. Fehler-Exit 1 erwartet, Signalzeiten mit date -Ins festhalten; kein Gerät bei Versorgung abstecken.

| Fall | Vorgehen | Erwartung |
|---|---|---|
| D6a | Audio-EOF aus IDLE/OFF (geprüften eigenen arecord-PID SIGTERM wie A) | sofort Rückfallvideo; neue Audiogen, Video bleibt gen 1; Hold/IDLE |
| D6b | beide Injektionen --lab-fail-audio-after 45 --lab-fail-video-after 45 | beide Freigaben false solange beide nicht verfügbar, IPC bleibt abfragbar; einzelne frische Generation zuerst im Rückfall, beide wieder gesund, Hold |
| D6c | zwei Audio-EOFs, dazwischen >65 s gesunder Audiobetrieb | budget_reset sichtbar, nächster Backoff wieder 1 s; neue Generation, Video erhalten |
| D6d | sechs gezielte Audio-EOFs, jede neue gesunde Generation abwarten, vor 60 s erneut auslösen | 1/2/4/8/16 s Backoff, nach sechstem Fehler EXHAUSTED; kein siebter Worker, Video bleibt verfügbar; in separatem 240-s-Lauf, bei unsicherem Cleanup sofort abbrechen |
| D6e | Core bei bevorstehender Video-Injektion (ca. 2 s vorher) 8 s per SIGSTOP pausieren, danach zwingend SIGCONT | Lease/Socket endet, beide Freigaben aus, auch bei erfolgreicher Recovery kein Encoding ohne erneuten Abgleich; neuer Epoch/Gen-OFF-Abgleich bei Reconnect |
| D6f | Core nach Medienfehler starten; Media regulär beenden und mit neuem privatem Socket im separaten Versuch neu starten; inkompatiblen v3/v4-Client testen | kein autonomes Encoding; UNKNOWN bei Verlust; kontrollierter Verbindungs-/Versionsabgleich, kein Downgrade |
| D6g | Cleanup-Blockade, dauerhaft fehlschlagende Hardwareinitialisierung, stale Generation | gezielte Softwaretests/Mocks, kein erzwungenes Blockieren echter Hardware oder Hot-Unplug; BLOCKED statt konkurrierender Geräteöffnung |

D6e: PID des tatsächlichen eigenen Core-Prozesses mit ps prüfen, nicht timeout/Shell. SIGSTOP nur mit garantiertem Aufheben (z.B. Shell-Trap für SIGCONT); wenn keine eindeutige PID oder keine sichere Aufhebung möglich, Test überspringen und Softwarefall nutzen. Die aktuelle Diagnose markiert Freigabe, nicht echte Übertragung. Bei D6f für tatsächlichen Media-Neustart bei laufendem Core denselben Socket-Pfad erst nach bestätigtem regulärem Cleanup erneut verwenden; der neue Prozess beginnt Generation 1 in neuer Verbindung, Core muss alte Statusdaten verwerfen. Ein neuer Socket bei getrenntem Core prüft nur Neuverbindung nach Neustart, nicht automatisches Reconnect zum alten Pfad. Keine Zwangsbereinigung verwaister Sockets ohne Diagnose.

## 6. Dauerlauf und Abschlusskriterien (D7/D8)

D7: nach Auswahl einer stabilen Konfiguration 30 min beaufsichtigter lokaler Test (--duration 1800, timeout 1830s; Core Dauer 1810, timeout 1840s). Alle 5 min geplante Bewegung/Geräusch, dazwischen Standby. Danach 2 h Laborlauf (--duration 7200, ausreichend Timeout, beaufsichtigt, gleiche Versorgung). Trends RSS/MemAvailable/Swap/Temperatur, keine ungewollten Fehler, saubere Abschaltung; Logvolumen prüfen. Vergleich mit Diagnose aus/an getrennt, falls Mess-Overhead vermutet. Feste 72-h-End-to-End-Prüfung T18 entfällt (08.12.2026); Akku-/IR-/Gehäuse- und Sicherheitsabnahme erst im späteren integrierten Aufbau. D8e.6 nutzt natürliche Haushaltsereignisse ohne Reizerzeugung.

D8: Nach den Messungen konkrete Auswahl Startreihenfolge/Puffer mit Nutzer abstimmen. Regressionstests und Hardware-Kurztests A/B/normaler Nachlauf nach tatsächlicher Code-/Standardänderung wiederholen. Feinere Isolation von Quelle, Analyse und Encoder separat umsetzen/prüfen: gesunde Quell-/Medienpfade bei isoliertem Analysefehler soweit möglich weiter verfügbar, Encoderfehler getrennt, kein unbelegter READY. GStreamer/Opus als nächster Medienbaustein: tatsächliche PCM-Quelle, expliziter Kanal, bounded queues, Zeitstempel, Opus-Start/Stopp und fehlerisolierte Ausgabe, zunächst RAM-Verbraucher. Dann AV-Synchronität, authentifiziertes WebRTC und Elternclientalarm. Kein lokaler Diagnose-/Recovery-Erfolg ersetzt diese Abnahme.

Ergebnisse D0–D8 getrennt als vorgeschlagen/implementiert/softwaregetestet/hardwaregetestet dokumentieren. Keine Änderung der Grenzwerte allein zur Vermeidung von Fehlermeldungen.

## 7. Software-CI

CI 47513105873 (Commit d870926): Ruff-Lint bestanden, 66/66 Dateien formatiert, jeweils 209/209 Tests unter Python 3.11 (15,13 s) und 3.13 (15,21 s), 18 zusätzliche Tests gegenüber Recovery (191). Diagnosemetrik/Zyklusaggregation, fehlende Ressourcenwerte, CPU-Differenzen, Startreihenfolgen/Stop, ALSA-Argumente, CLI, Runner-Syntax und CSV-Auswertung geprüft. Beide Recovery-Integrationstests mit simulierten Quellen und echten Unix-Sockets zusätzlich bei aktivierter Diagnose bestanden. Anfängliche Lint-/Formatbefunde behoben; Prüfregeln unverändert. Serienrunner auf Zielhardware, reale ALSA-Aushandlung, Mess-Overhead und D0–D8 Hardwareprüfungen noch offen. Keine Änderung der Standardkonfiguration oder Betriebsfreigabe.

## 8. Erste Hardwaremessungen D0/D2a

D0/D2a (05.12.2026, Nutzerausgabe und summary.csv): ALSA akzeptiert alle drei angeforderten Puffer (3840/7680/11520 Frames, 80/160/240 ms), S32_LE Stereo 48000 Hz exakt, Periodengröße 960/20 ms, msbits 20, monotone ALSA-Zeitstempel, alle drei isolierten 3-s-arecord-Aufnahmen Exit 0. Ausgang: 415 MiB RAM, 268 MiB verfügbar, 9 MiB Swap belegt, 36,5 °C, cpu-thermal, get_throttled=0x0, kein arecord-Prozess. D0-Hardwareparameter bestätigt. D2a fünf parallele Starts mit 80 ms: Lauf 1 eine Overrun-Textmeldung, failure_seen=True, Audio gen 2, Video gen 1; Läufe 2–5 keine Xrun-Meldungen, failure_seen=False, beide gen 1. Alle fünf final_cleanup_confirmed=True, Clipping 0, je 50 Ressourcensamples. Audio max. Empfangsabstände je Lauf 258,569/134,756/167,258/130,724/138,869 ms, max. Fertigstellungsabstand 258,075 ms; erste Blockankunft je Generation über Serie maximal 161,318 ms. Kamera max. Empfangsabstand 50,050 ms, Analyse max. Abstand 148,531 ms. Nur Lauf 1 mit PTS-Messwert (40,017 ms), übrige null. System-CPU Spitzen 48,54–52,29 %, Media-CPU Spitzen 93,28–105,83 % bezogen auf einen Kern, Media-RSS max. 65280 KiB, MemAvailable min. 194900 KiB (190,33 MiB), Swap max. 10208 KiB (9,97 MiB), Temperatur max. 41,856 °C. Keine erkennbare Ressourcenknappheit aus diesen Stichproben, kurzfristige Scheduling-/I/O-Verzögerungen nicht ausgeschlossen. D2a Diagnoseausgabe/Serienabschluss bestätigt, fehlerfreie Startanforderung nicht bestanden (1/5 Läufe mit Xrun, kein belastbarer Langzeitanteil). Empfangsabstände im Python-Prozess einschließlich Pipe/Pufferung sind nicht ALSA-Hardwarepufferfüllung; keine direkte Ableitung einer Mindestpuffergröße. Rohlogs/results.csv und Throttling-vor/nach-Dateien fehlen, daher Zeitpunkt/Fehlerablauf/Recovery-Dauer, Encoderstartursache, Exit-Codes, vollständige IPC-/Health-Verläufe und neue Throttling-Flags nicht verifiziert. D1 isolierte Audio-Referenz, D2b/c und D3a/b unverändert durchführen; D2a-Lauf 1 Media/Core-Logs und results.csv nachreichen. Keine Code-, Schwellen- oder Pufferänderung.

## 9. Vergleich D1/D2b/c/D3a/b und Fehleranalyse D2a (05.12.2026)

D1: fünf isolierte 20-s-Audioläufe, jeweils 1000 Blöcke/900 gültig/0 aktiv/0 Clipping, max. Empfangsabstände 35,8/35,7/35,4/35,8/35,4 ms; regulärer Abschluss in allen Logs, keine Xrun-Meldungen. Erster RMS-Wert vor Warmup -24,24 bis -22,94 dBFS, keine Aktivierung. Keine kontrollierte Prüfung leiser relevanter Geräusche in dieser Serie. Separater Testpfad, Zeitbasis der Maximalwerte nicht zwingend identisch.

| Test | Variante | Fehlerfreie Starts laut CSV | Xrun-Meldungen | Audio Empfang Max. ms (min/median/max der Laufmaxima) | Audio Fertigstellung max. ms | Kamera max. ms | Analyse max. ms | System-CPU max. % |
|---|---|---:|---:|---|---:|---:|---:|---:|
| D2a | parallel 80 ms | 4/5 | 1 | 130,72/138,87/258,57 | 258,08 | 50,05 | 148,53 | 52,29 |
| D2b | audio-first 80 ms | 5/5 | 0 | 145,75/164,76/172,20 | 169,95 | 45,53 | 137,97 | 54,31 |
| D2c | video-first 80 ms | 5/5 | 0 | 22,46/22,90/23,61 | 23,91 | 69,15 | 213,01 | 40,40 |
| D3a | parallel 160 ms | 5/5 | 0 | 135,55/136,84/141,24 | 146,75 | 45,12 | 139,00 | 53,04 |
| D3b | parallel 240 ms | 5/5 | 0 | 127,70/133,06/134,92 | 148,37 | 45,08 | 138,80 | 53,27 |

Alle 25 AV-Läufe mit final_cleanup_confirmed=True, Clipping 0, je 50 Ressourcensamples. 24/25 ohne failure_seen, nur D2a Lauf 1 Audio gen 2, ansonsten beide gen 1. Encoder-PTS nur D2a Lauf 1 (40,017 ms), sonst null. Über alle AV-Läufe: MemAvailable min. 190624 KiB (186,16 MiB), RSS max. 65328 KiB (63,80 MiB), Swap max. 10208 KiB (9,97 MiB), Temperatur max. 43,470 °C, System-CPU max. 54,31 %, Media-CPU max. 105,83 % eines Kerns. D2c erster Audioempfang 38,09–51,34 ms relativ zur eigenen Generation; gestaffelter Start zusätzlich 4 s vor Audiostart, Gesamtzeit bis beide gesund aus CSV nicht messbar. D2c erhöhte Video-/Analyseabstände gegenüber parallel, weiterhin unter bisherigen Health-Grenzen. 20-s-Läufe, bei gestaffeltem Start nur ca. 16 s gemeinsamer Betrieb; kein Langzeit- oder Encoderlastvergleich. Ergebnisse der 25 Starts stützen Kamerainitialisierung als Last-/Scheduling-Hypothese; nicht Beweis einer konkreten Treiberursache. Audioempfangsabstände sind keine ALSA-Pufferfüllung.

D2a Lauf 1 Rohlogs: Audio-/Video-Workerstart 12:18:51,812/813. Overrun mindestens 8,197 ms laut arecord während libcamera-Initialisierung vor Camera started und vor Encoderstart; EOF-Fehlerlog 12:18:52,802, BACKOFF 52,844 (41 Blöcke, max. Empfang 258,569 ms/Fertigstellung 258,075 ms), Camera started 52,864. Audio gen 2 RESTARTING 12:18:53,866, Video MONITORING 55,253, Core FALLBACK 55,259, Encoder ACTIVE 55,627 (kein Motion-/VOX-Ereignis), Audio HEALTHY 55,935 (+3,133 s ab Fehlerlog), Core RECOVERY_HOLD 55,993, beide Freigaben im Media 56,143 (+3,341 s). Audio gen 2 final 896 Blöcke, Empfang max. 27,517 ms/Fertigstellung 29,949 ms, kein weiterer Fehler. Video gen 1, 408 Frames, 191 Analysen, PTS max. 40,017 ms, Empfang max. 46,209 ms, erste Frame-Latenz 178,266 ms. IPC epoch 1 bis regulärem Testende; Kamera geschlossen 12:19:12,779, final beide cleanup_safe und worker_finished true. RECOVERY_HOLD noch nicht abgelaufen (20-s-Test). Fehlerdauer vor EOF nicht exakt zeitstempelbar, Xrun-Angabe nicht gleich Gesamtdauer der Blockierung. Keine results.csv/Throttling-vor/nach-Dateien und keine Rohlogs der anderen AV-Läufe vorliegend; tatsächliche Exit-Codes, lückenlose IPC-/Health-Verläufe und neue Throttling-Flags für Gesamtserie noch nicht verifiziert.

D4-Empfehlung: video-first 80 ms mit 4-s-Staffel als bester Kandidat, kein Standardwechsel. Je 20 weitere Starts parallel 80 und video-first 80, in vier abwechselnden Gruppen je 5 (Reihenfolge der Varianten je Gruppe umkehren, Bedingungen vergleichbar halten). Befehle: bash ~/child-client/scripts/test_startups.sh parallel 80 5 20 bzw. bash ~/child-client/scripts/test_startups.sh video-first 80 5 20. Alle Ergebnisordner, summary.csv/results.csv, before/after und Rohlogs von Fehlerläufen sichern; tatsächliche Startzeiten bis beide MONITORING aus Logs bestimmen. Vorläufiges Ziel für D2c-Kandidat: 0/20 unerwartete Fehler/Generationswechsel, vollständiges Cleanup, keine Clipping-/neuen Throttling-Befunde, alle Health-Grenzen eingehalten; Audioempfangsabstände möglichst unter 80 ms, aber keine neue Health-Grenze. Wenn erneut Fehler auftreten, erst Ursache analysieren; ggf. video-first 160 ms separat prüfen. 0/20 ist keine Garantie für Ausfallfreiheit. Fester 4-s-Abstand ist Laborparameter; spätere produktive Startstaffel mit beobachteter Kamerabereitschaft und begrenztem Timeout, ohne gesunden Audiopfad bei Kamerafehler auszuschließen, gesondert entwerfen. D5–D8 bleiben offen. Keine Code-, Standardwert-, IPC- oder Grenzwertänderung und keine Betriebsfreigabe.

## 10. D4-Bestätigung (05.12.2026)

Archiv babycam-startup-results.tar.gz ausgewertet: 8 Ergebnisordner, 176 Dateien (40 Media-/40 Core-Logs, 80 Throttling-Dateien, 8 Settings, 8 results.csv; keine summary.csv im Archiv). Vier alternierende Gruppen je 5+5 Starts, je 20 parallel 80 ms und video-first 80 ms; alle Laufdauer 20 s ab erstem Workerstart, VOX -55 dBFS, Hold 30 s. Zeitraum 12:58–13:19 Uhr. Rohlogauswertung statt CSV. D4 für Kandidat bestanden. Beide Varianten 20/20 ohne Xrun oder Recovery, beide Generationen 1, final failure_seen=False, alle Worker beendet und Cleanup bestätigt. Alle Media Exit 0, Core Exit 1; jeweils genau ein Core-Disconnect am regulären Media-Ende (nach Widerruf, vor abgeschlossenem Cleanup), IPC epoch 1 bis dahin; kein beobachteter Verbindungsverlust im laufenden Test. 80/80 get_throttled=0x0, Clipping 0. 

| Metrik | parallel | video-first |
|---|---:|---:|
| Audio-Empfang min/median/max der Laufmaxima (ms) | 126,85/134,31/145,21 | 21,75/22,57/25,54 |
| Audio-Fertigstellung max. (ms) | 146,94 | 25,23 |
| Erster Audioblock ab eigener Health-Erstellung min–max (ms) | 136,55–154,46 | 37,45–58,32 |
| Kameraempfang max. (ms) | 73,68 | 76,58 |
| Analyse max. (ms) | 162,92 | 211,87 |
| Beide MONITORING Media ab erstem Workerstart min/median/max (s) | 3,287/3,334/3,360 | 6,059/6,065/6,095 |
| Beide MONITORING Core ab erstem Workerstart min/median/max (s) | 3,298/3,404/3,412 | 6,084/6,102/6,111 |
| System-CPU max. % | 53,27 | 42,31 |
| Media-CPU max. % eines Kerns | 105,54 | 100,84 |
| RSS max. KiB | 65680 | 65348 |
| MemAvailable min. KiB | 194424 | 196564 |
| Swap KiB (konstant) | 8228 | 8228 |
| CPU-Temperatur max. °C | 47,236 | 45,084 |

Audio-Worker bei video-first 4,001–4,006 s nach Video-Worker gestartet; Camera started 0,648–0,700 s nach Videostart (parallel 0,901–0,963 s). 798–800 Audioblöcke je gestaffeltem Lauf versus 999–1001 parallel, erwartete kürzere Aufnahmedauer. Kameraanalysen 190–191 versus 188–192. Audioempfangsmaximum 82,4 % geringer, alle 20 unter 80 ms. Videoanalyseabstände höher, innerhalb 350-ms-Grenze. D4 ist kein gleich langer gemeinsamer AV-Dauerlauf. Bei parallel in babycam-startups.dvkL0k1z/run-03 zwei beobachtete Sound-Aktivierungen 13:19:10,619 und 15,494 im Core, Motion=False, ein Encoderzyklus, 381 Frames, PTS max. 40,008 ms, Empfang max. 73,708 ms, erste Frame-Latenz ab Encoderstart 159,930 ms; normaler Stop am Testende. Kein Beleg, ob Geräusche relevant oder Fehlalarm, keine Pegel-/Umgebungsdaten. Andere 39 Läufe Encoder OFF, keine PTS-Messung, daher kein Encoderlastvergleich. Kurze 20-s-Läufe enden vor 30-s-Hold bei Ereignis. 

Gesamt D2a+D4 parallel 80: 24/25 ohne Fehler, 1/25 Xrun; D2c+D4 video-first 80: 25/25 ohne Fehler. Nicht als nachgewiesene Langzeitausfallwahrscheinlichkeit interpretieren. D4 bestätigt den deutlichen Vorteil der Staffelung bei Empfangsabständen, nicht statistisch gesicherte Reduktion der Xrun-Rate; Ursache auf Treiber-/Schedulingebene weiterhin offen. Rohlogs/Exit-/Throttlingdaten der früheren übrigen D1–D3-Serien nicht Teil dieses Archivs. 

Empfehlung zur nächsten Umsetzung (noch nicht beschlossen/implementiert): Video zuerst, 80 ms beibehalten, ereignisbasierter Start nach beobachteter frischer Video-MONITORING-Initialisierung statt starrer 4-s-Wartezeit, zusätzlich begrenzte Wartezeit und sofortige Audioinitialisierung bei Videofehler. Initiale Koordination darf Recovery des gesunden Pfads und Freigabegrenzen nicht aufheben; erst nach bestätigtem Status beider Pfade regulärer Betrieb. Die 4-s-Variante ist hardwaregeprüft, die dynamische Alternative nicht. Eigenen Laborvergleich mit reproduzierbaren Starts, Startfehler-/Timeout-Tests und Software-CI vor Standardwechsel durchführen. D5 Ereignis-/Encoderlast und VOX bei vorgesehenem Mikrofonabstand, D6 IPC-/Recovery-Randfälle, D7 Dauerlauf, D8 verbleibende Medienbausteine offen. Keine Änderung von Code, Standardwerten oder Grenzwerten, kein Merge/Deployment, keine Betriebsfreigabe.

## 11. D4a – dynamische Startkoordination (05.12.2026)

Nutzerfreigabe zur Implementierung: Audioaufnahme und VOX erst nach initialisierter, gesunder Bewegungsanalyse; bei Videofehler sofortiger Audiostart, bei ausbleibender Gesundheit begrenzte Wartezeit. Implementiert als explizite Laborvariante `--lab-recovery --lab-diagnostics --lab-start-order dynamic`. Standard parallel bleibt bis D4a-Hardwarevergleich unverändert; 80 ms ALSA-Puffer, bisherige VOX-Kalibrierung, IPC v4, Health-Grenzen, Recovery und Autorisierung unverändert.

Optionale YAML-Einstellung `health.audio_start_timeout: 4.0` (Sekunden, 0,1–10, Standard 4); unabhängig vom Health-Startup-Timeout. Monotone Wartezeit ab Video-Startanforderung, Abfrage alle höchstens 50 ms; Audio startet einmalig nach MONITORING mit initialisierter Analyse, realen Samples und gültigem Kamera-/Analysealter, bei FAILED oder Timeout. Kein künstlicher Health-Fehler bei Koordinationstimeout. Audio-Domäne und ihre eigene Health-Uhr entstehen erst beim tatsächlichen Start. Stop/Laufzeitende verhindern zweiten Start; Video-Fehlerinjektion während der Wartezeit wirksam. Audioinjektion im dynamischen Modus erst nach dem Koordinationstimeout zulässig. IPC-Socket wie bei fester Staffelung erst nach beiden Startanforderungen, keine Änderung des Wire-Schemas. Keine Garantie gegen native Blockade des gesamten Prozesses.

Diagnose: `kind=startup`, `audio_start_reason=motion_healthy|video_failed|timeout`, `video_wait_ms`, `video_state`, `video_reason`. CSV ergänzt Startgrund und Wartezeit. D4a: vier Gruppen je fünf dynamische 20-s-Starts und fünf feste video-first 80-ms-Referenzstarts, Reihenfolge abwechseln; `bash ~/child-client/scripts/test_startups.sh dynamic 80 5 20`. Gleiche VOX-Konfiguration (-55 dBFS im bisherigen D4-Aufbau), gleiche Umgebung. Ziele 20/20 ohne unerwartete Fehler/Recovery, Cleanup vollständig, keine neuen Throttling-Flags oder Clipping, alle Health-Grenzen eingehalten; Startgrund motion_healthy und Vergleich mit D4 (Audioempfang max. möglichst unter 80 ms, Gesamtstart kürzer als feste Staffel). Fehler-/Timeout-Fallback separat testen (kurzer konfigurierter Koordinationstimeout bzw. Video-Injektion während Warmup). Kein Einsatz am Kind. Softwaretests ergänzt, Ausführung und Hardwareprüfung noch nicht bestätigt.


## 12. D4a – regulärer Startvergleich auf Zielhardware (05.12.2026)

Archiv babycam-D4a-results-20261205-134156.tar.gz: 184 Dateien, 8 Gruppenordner, 40 Media-/40 Core-Logs, 80 Throttling-Dateien, je 8 settings.txt, results.csv und summary.csv. Chronologisch vier wechselnde Gruppen je 5+5, Zeitraum 13:41:58–14:04:39. Je 20 dynamisch und video-first, 80 ms ALSA-Puffer, 20-ms-Periode, 48 kHz, -55 dBFS VOX, 30 s Hold, 20 s Gesamtlaufzeit. Timeout 4 s. Software-CI 47520517224 für 13eb709 bestanden: Ruff-Prüfung/Format und 225 Tests je Python 3.11/3.13.

Regulärer D4a-Startvergleich bestanden: alle 40 Media Exit 0, Core Exit 1 am regulären Testende, beide Generationen 1, failure_seen=False, kein Xrun, kein Clipping, alle 40 mit beiden Workern beendet und Cleanup bestätigt. Alle 80 Throttling-Messungen 0x0. Je Lauf genau ein Core-Disconnect nach ca. 20 s am regulären Ende, verbundene IPC-Epoch durchgehend 1. Keine unerwarteten Verbindungsverluste im beobachteten Laufzeitfenster.

| Metrik | dynamic | video-first |
|---|---:|---:|
| Audiofreigabe ab Videoanforderung, min/median/max (ms) | 3105,255/3135,453/3234,931 | feste Staffel 4000 |
| Audio-Workerstart ab erstem Workerstart, Median (s) | 3,137 | 4,002 |
| Beide MONITORING Media ab erstem Workerstart min/median/max (s) | 5,171/5,210/5,294 | 6,060/6,066/6,085 |
| Beide MONITORING Core min/median/max (s) | 5,238/5,265/5,359 | 6,095/6,103/6,111 |
| Audioempfang min/median/max der Laufmaxima (ms) | 21,67/22,98/28,90 | 21,43/22,50/23,85 |
| Audiofertigstellung max. (ms) | 31,80 | 26,73 |
| Kameraempfang max. (ms) | 101,11 | 71,57 |
| Analyse max. (ms) | 237,12 | 212,20 |
| Audioblöcke min–max | 838–844 | 798–801 |
| Kameraanalysen min–max | 190–195 | 190–191 |
| System-CPU max. % | 40,78 | 44,12 |
| Media-CPU max. % eines Kerns | 101,21 | 100,82 |
| RSS max. KiB | 65704 | 65308 |
| MemAvailable min. KiB | 200364 | 201612 |
| Swap max. KiB | 13836 | 13836 |
| Temperatur max. °C | 46,160 | 45,084 |

Alle 20 dynamischen Starts mit motion_healthy und video_state MONITORING, kein Timeout/Fault-Fallback in dieser Serie. Media-Gesamtstart Median um 0,8565 s (14,1 %) verkürzt, selbst dynamisches Maximum schneller als festes Minimum. Längste Freigabewartezeit 3,235 s, ca. 765 ms Reserve gegenüber 4 s. Audioempfangsmaxima alle unter 80 ms; Analyseabstände unter 350 ms. Kein Nachweis einer Hardwarepufferfüllung aus Empfangsabständen.

Vier dynamische Läufe mit je einem H.264-Zyklus durch Geräuschereignis, 321/293/204/93 Frames (911 gesamt), max. PTS-Abstand 40,012 ms. Kein Motion-Ereignis. Ein fester Lauf mit Sound-Aktivierung kurz vor Testende, Encoder blieb OFF; kein kontrollierter gleicher Encoderlastvergleich. Dynamisch ohne Encoder (16 Läufe): max. Audioempfang 25,32 ms, Audiofertigstellung 25,68 ms; Kameraempfang/Analysemaxima 101,11/237,12 ms auch ohne Encoder. Keine Rohmedien oder kontrollierten akustischen Referenzereignisse; relevante Geräusche versus Fehlalarme nicht bestimmbar. Kurze Laufzeit begrenzt Nachlaufbeobachtung; kein Langzeitnachweis.

Empfehlung: dynamisch/80 ms als Kandidat, Timeout 4 s vorerst beibehalten; separate gezielte D4a-Fallbacktests mit temporär kurzem Koordinationstimeout und Video-Fehlerinjektion während Warmup. Erst danach Standardwechsel. D5 kontrollierte Ereignis-/Encoderlast und VOX bei vorgesehenem Mikrofonabstand, D6 IPC-/Recovery-Randfälle, D7 Dauerlauf, D8 verbleibende Medienbausteine offen. Nur Dokumentation; kein Code-, Standardwert-, Wire- oder Hardwarewechsel, kein Merge/Deployment, keine Produktfreigabe.


## 13. D4b/D4c – gezielte Start-Fallbacks auf Zielhardware (05.12.2026)

Archiv babycam-D4bc.C7qIDBle.tar.gz: 49 Dateien, je 5 Media-/Core-Logs und je 10 Throttling-Dateien pro Test, settings.txt/results.csv/summary.csv je Test, beide Versionsausgaben 0.2.1.dev0, completion.txt. Alle zehn Läufe vollständig (45 s plus Cleanup; Media-Logs 20:08:57–20:18:16). Dynamic, ALSA 80 ms/20 ms/48 kHz, VOX -55 dBFS, Motion-Warmup 2 s, Health-Startup 8 s, Kameraalter 2 s, Analysegrenze 350 ms, Hold 30 s. D4b: Koordinationstimeout 1 s ohne Injektion. D4c: 4 s mit einmaliger Videofehlerinjektion bei 1,5 s. 

D4b: Timeout-Funktion 5/5 korrekt, jedoch Gesamtprüfung nur teilweise bestanden (4/5 ohne unerwarteten Fehler/Recovery). Audiofreigabe 1000,253–1001,140 ms (Median 1000,278), stets timeout bei Video STARTING und video_reason null. Alle Läufe erreichen beide MONITORING; Media Exit 0 in Läufen 2–5, Exit 1 in Lauf 1 aufgrund realen ALSA-Overruns. Audioempfangsmaxima der vier fehlerfreien Läufe 80,64–86,19 ms. Bei Lauf 1 Audio gen 1 nach 16 Blöcken unerwartetes ALSA-Ende (fatal overrun mindestens 148,134 ms laut arecord, Empfangs-/Fertigstellungsmaximum 410,93/412,63 ms). Video gestartet 20:08:58,421; Audiostart nach 1,005 s; Camera started bei +1,795 s, Audiofehlerlog +1,803 s, BACKOFF +1,844 s; Audio gen 2 startet +2,865 s, HEALTHY +4,926 s, beide MONITORING +4,928 s; nach Recovery 2106 Audioblöcke, max. Empfang/Fertigstellung 34,78/35,11 ms, Video gen 1 erhalten. Recovery-Hold endet, Encoder OFF +35,458 s; IPC epoch 1 ab erstem Connect erhalten. Lauf 5 ein Encoderzyklus mit 477 Frames nach Sound-Aktivierung; Lauf 1 ein Recovery-Zyklus mit 763 Frames. Keine Motion-Aktivierung im Core. Der kurze Testtimeout erzwingt Startlastüberlappung; erneuter Xrun während Kamerainitialisierung stützt Scheduling-Hypothese, beweist keine spezifische Ursache. Keine Unterdrückung des Fehlers.

D4c: alle 5/5 bestanden im vorgesehenen Funktionsumfang. Audiofreigabe 1509,273–1546,986 ms (Median 1530,041), stets video_failed bei FAILED mit lab_injected_video_fault. Audiostart 2–3 ms nach Injektionslog; Kamera-Cleanup 460–542 ms, Video gen 2 startet nach 1,009–1,028 s, Audio MONITORING nach 2,060–2,079 s, logische Audiofreigabe nach 2,266–2,285 s, Video HEALTHY nach 3,545–3,665 s, H.264 ACTIVE nach 3,818–4,034 s (alles relativ zur Injektion). Audio gen 1 bleibt erhalten, 2171–2175 Blöcke final, je genau eine Video-Recovery, kein Audiofehler/Xrun. Core meldet DEGRADED, RECOVERY_HOLD und danach IDLE in jedem Lauf. Alle Encoder OFF vor Testende, je ein Recovery-Zyklus (746/746/747/745/745 Frames, gesamt 3729; kein protokolliertes Sound-/Motion-Ereignis im Core). IPC epoch 1 ab Erstverbindung erhalten; IPC v4 startet erst nach initialer Audio-Startanforderung, daher kein Beleg für Statusübertragung vor diesem Zeitpunkt. Media Exit 1 in allen D4c-Läufen wegen verriegelter Fehlerhistorie erwartet. In beiden Serien Core Exit 1 am regulären Testende, je genau ein Disconnect; alle 10 finale Worker-Cleanups bestätigt und finale Pfade ohne Fault. 20/20 get_throttled=0x0, Clipping 0. Archiv completion script_exit=1 entspricht der D4b-Abweichung; nicht vorzeitiger Abbruch.

| Metrik | D4b | D4c |
|---|---:|---:|
| Audioempfang min/median/max der Laufmaxima (ms) | 80,64/86,02/410,93 | 80,38/83,49/93,33 |
| Audiofertigstellung max. (ms) | 412,63 | 103,25 |
| Kameraempfang max. (ms) | 98,76 | 54,31 |
| Analyse max. (ms) | 150,64 | 138,35 |
| Encoder-PTS max. (ms) | 40,014 | 40,042 |
| System-CPU max. % | 45,67 | 52,26 |
| Media-CPU max. % eines Kerns | 101,00 | 101,24 |
| RSS max. KiB | 65832 | 65956 |
| MemAvailable min. KiB | 197540 | 191424 |
| Swap max. KiB | 0 | 22288 |
| Temperatur max. °C | 42,932 | 46,160 |

Alle D4c-Audioempfangsmaxima über 80 ms trotz fehlender XRuns. Empfangsabstände in Python/Pipe sind nicht ALSA-Pufferfüllung; 80 ms ist Zielwert, keine neue Health-Grenze. D4b-Fehler nicht durch Durchschnittswerte verschleiern. D4a 20/20 regulär fehlerfrei, D4c 5/5 gezielte Fehler korrekt, D4b 5/5 Timeout-Freigaben, aber ein unerwarteter Audiofehler. Kandidat dynamisch/4 s/80 ms bleibt sinnvoll, kein sofortiger Standardwechsel empfohlen. Vorschlag D4b.2: 5 Läufe mit realem 4-s-Koordinationstimeout, künstlich verlängertem Motion-Warmup 5 s bei sonst unveränderter Konfiguration (Health-Startup 8 s); dadurch Timeout bei laufender Kamera, ohne absichtlich in die frühe Hardwareinitialisierung einzugreifen. Dieser Test repräsentiert verzögerten Analyse-Warmup, keine native Kamerablockade. Bei Bedarf separater 1-s-Stressvergleich 160 ms, nicht als stillschweigende Pufferänderung. Physischer Defekt und gemeinsame native Blockade nicht geprüft, kein Langzeitnachweis. D5–D8 offen. Nur Dokumentation, keine Code-, Standardwert-, Wire- oder Hardwareänderung, kein Merge/Deployment, keine Produktfreigabe.


## 14. D4b.2 – regulärer 4-s-Timeout bei verlängertem Analyse-Warmup (05.12.2026)

Archiv babycam-D4b2.lEOlAZPV.tar.gz ausgewertet: 26 Dateien, 5 Media-/5 Core-Logs, 10 Throttling-Dateien, settings.txt/results.csv/summary.csv, beide Versionsausgaben 0.2.1.dev0, completion.txt mit script_exit=0. Media-Logs 20:27:02–20:31:48. Dynamic, 4 s Koordinationstimeout, künstlich 5 s Motion-Warmup, Health-Startup 8 s, Kameraalter 2 s, Analysegrenze 350 ms, ALSA 80 ms/20 ms/48 kHz, VOX -55 dBFS, Hold 30 s, 45 s Laufzeit, keine Injektion.

D4b.2 bestanden im definierten Umfang: alle 5 Timeout-Freigaben bei Video STARTING und video_reason null, Wartezeit 4000,206–4000,592 ms (Median 4000,239 ms), damit innerhalb der Testtoleranz 4000–4100 ms. Kamera gestartet 0,672–0,768 s nach Video-Workerstart, bei Audiofreigabe bereits >3 s in Betrieb. Alle Audio-Workerstarts nach 4,001 s (Logauflösung 1 ms). Beide MONITORING Media nach 6,084–6,151 s (Median 6,089 s), im Core nach 6,154–6,189 s (Median 6,187 s). Keine künstliche Fehlermeldung durch Timeout, beide Generationen 1, keine XRuns, keine Recovery, alle finalen Faults null, failure_seen=False, vollständiges Cleanup. Media Exit 0, Core Exit 1 am regulären Testende in allen Läufen. IPC epoch 1 ab Erstverbindung erhalten; je genau ein Core-Disconnect nach 45,027–45,127 s am Ende. Keine Aussage über IPC vor initialer Audio-Startanforderung. 10/10 Throttling-Messungen 0x0, Clipping 0. Rohlogs und CSV konsistent.

| Metrik | D4b.2 |
|---|---:|
| Audioempfang min/median/max der Laufmaxima (ms) | 82,01/83,17/84,56 |
| Audiofertigstellung max. (ms) | 102,48 |
| Erster Audioempfang min–max (ms) | 37,41–48,04 |
| Kameraempfang max. (ms) | 106,58 |
| Analyse max. (ms) | 145,66 |
| Audioblöcke min–max | 2049–2050 |
| Kameraanalysen min–max | 440–445 |
| System-CPU max. % | 41,84 |
| Media-CPU max. % eines Kerns | 101,12 |
| RSS max. KiB | 65804 |
| MemAvailable min. KiB | 212288 |
| Swap KiB (konstant) | 13888 |
| Temperatur max. °C | 44,008 |

Audioempfangsmaxima erneut in allen Läufen leicht über 80 ms trotz fehlender XRuns. Empfangsabstände in Python/Pipe sind keine ALSA-Pufferfüllung, 80 ms Vergleichsziel und keine Health-Grenze. Lauf 4: ein Sound-only-Ereignis im Core, Encoder ACTIVE 314 ms nach beobachteter Core-Sound-Aktivierung, 468 H.264-Frames, PTS-Maximalabstand 40,007 ms, beide Analysen gesund. Nachlauf beim regulären Testende noch nicht abgelaufen; kein kontrollierter Last-/VOX-Test oder Beleg der Geräuschrelevanz.

Startdiagnose: D4a 20/20 regulär dynamisch fehlerfrei, D4c 5/5 initiale Videofehler korrekt mit unabhängiger Recovery, D4b.2 5/5 reguläre Timeout-Dauer bei verzögertem Warmup fehlerfrei. D4b mit 1 s bleibt teilweise bestanden wegen eines realen XRuns bei überlappender Kamerahardwareinitialisierung; erfolgreiche Audio-Recovery dokumentiert, Ursache offen. D4b.2 prüft verzögerte Analyse bei laufender Kamera, keine reale Hardwareblockade. Empfehlung: dynamisch/4 s/80 ms als Standard für Recovery-Modus übernehmen, explizite Vergleichsvarianten und Recovery erhalten; Umsetzung/Freigabe separat, D5–D8 offen. Keine Garantie gegen native Gesamtprozessblockade, kein Langzeitnachweis, keine Produktfreigabe. Nur Dokumentation, keine Code-/Parameteränderung, kein Merge/Deployment.


## 15. D4.3 – dynamischer Recovery-Standard (05.12.2026)

Nutzerfreigabe nach D4a/D4c/D4b.2: dynamische initiale Startkoordination als Standard des IPC-v4-Recovery-Modus implementiert, unabhängig von `--lab-diagnostics`. Gemeinsamer Default `dynamic` für CLI und Runtime. Der in D4a–D4b.2 erprobte Algorithmus bleibt unverändert: Video zuerst, Audio nach gesunder initialisierter Bewegungsanalyse, bei FAILED sofort oder bei Erreichen des konfigurierten `health.audio_start_timeout` (Standard 4 s). Einmalige Startentscheidung, keine erneute Kopplung bei Recovery. ALSA 80 ms, 20-ms-Periode, Health-Grenzen, Warmup, VOX-Konfiguration, Backoff, IPC-Schema und Freigabegrenzen unverändert. Kein Eingriff in ältere Labormodi. Kein produktiver Netzwerkdienst.

`babycam-media --lab-recovery` und `babycam-media --lab-recovery --lab-diagnostics` verwenden nun standardmäßig dynamic; explizite Vergleichsvarianten `--lab-start-order parallel|audio-first|video-first|dynamic` und Puffervergleich weiterhin nur mit Diagnose. Eine einmalige strukturierte Startup-Logmeldung (Startgrund, Wartezeit, Videozustand) bleibt auch ohne Diagnose erhalten, keine periodische Ressourcen-/Generationsdiagnose ohne Opt-in. IPC-Socket wie bisher erst nach beiden Startanforderungen. Audiofehlerinjektion bei dynamischem Start auch ohne Diagnose nur nach konfiguriertem Timeout zulässig; explizite Parallelvariante weiterhin ohne diese Einschränkung.

Regressionen: CLI-Default mit/ohne Diagnose, Varianten, konfigurierter Timeout und Injektionsvalidierung; bestehende Worker-/Unix-Socket-Integration in beiden Ausfallrichtungen mit und ohne Diagnose, Nachweis gesunder Videoanalyse vor initialem Audiostart und nur einmaliger Startkoordination. Software-CI für diese Änderung zunächst offen. Hardware-Sollprüfung nach Installation: fünf reguläre Recovery-Starts ohne Diagnose und ohne explizite Startreihenfolge (mit lokalem Core, privatem Socket), jeweils motion_healthy, beide MONITORING, Generation 1, kein Xrun, reguläres Cleanup; danach D5. D4b-Stressbefund (1 s, ein Xrun) bleibt dokumentiert; keine Garantie gegen native Gesamtprozessblockade. Kein Merge/Release/Deployment, keine Produktfreigabe.

D4.3 Software-CI 47560755541 für Commit 9eac47d bestanden: je 229/229 Tests unter Python 3.11 (18,97 s) und 3.13 (18,62 s), Ruff-Lint und Formatprüfung erfolgreich (67 Dateien). Vier zusätzliche Testfälle gegenüber 225, einschließlich Default-Timeout-Validierung und Recovery-Integration ohne Diagnose. Zielhardware-Regression des neuen Defaults bleibt offen. Kein Merge/Release/Deployment oder Produktfreigabe.


## 16. D4.3 – abschließende Hardware-Regression ohne Diagnose (05.12.2026)

Archiv babycam-D43.JBCSfihl.tar.gz: 26 Dateien, 5 Media-/5 Core-Logs, 10 Throttling-Dateien, settings.txt, summary.csv, config-check.log, zwei Versionsausgaben 0.2.1.dev0 und completion.txt. Skript Exit 0, completed=5, passed=5, planned=5, config_unchanged=yes. Konfiguration gültig. Laut Settings impliziter Standard, Diagnose deaktiviert, ALSA-Softwarestandard 80 ms/20 ms (nicht erneut am Gerät ausgehandelt), Timeout 4 s, Motion-Warmup 2 s, Health-Startup 8 s, Kameraalter 2 s, Analysegrenze 350 ms, VOX -55 dBFS, Hold 30 s, 20 s Laufzeit. Zeitraum 20:44:45–20:47:33. CSV mit Rohlogs abgeglichen.

| Lauf | Audiofreigabe (ms) | Kamera gestartet (s) | Beide MONITORING Media (s) | Beide MONITORING Core (s) | Analysen | Audioblöcke |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 3120,208 | 0,662 | 5,188 | 5,284 | 191 | 843 |
| 2 | 3093,921 | 0,637 | 5,168 | 5,270 | 191 | 844 |
| 3 | 3113,661 | 0,657 | 5,193 | 5,280 | 191 | 844 |
| 4 | 3127,868 | 0,671 | 5,195 | 5,272 | 191 | 844 |
| 5 | 3103,196 | 0,647 | 5,170 | 5,244 | 190 | 843 |

Zeiten ab initialem Video-Workerstart, Audiofreigabe aus monotoner Startup-Diagnose. Je genau eine strukturierte Startup-Meldung, motion_healthy, Video MONITORING, video_reason null; keine periodischen Diagnosedaten. Audio-Workerstart 3,095–3,129 s. Audiofreigabe Median 3113,661 ms, minimale Reserve zum Timeout rund 872 ms. Beide MONITORING Media Median 5,188 s (Spannweite 27 ms), Core 5,272 s. Median Media gegenüber D4a video-first 6,066 s um 0,878 s (14,5 %) kürzer; gegenüber D4a dynamic 5,2095 s nur rund 22 ms Unterschied, kein kontrollierter Nachweis eines Diagnose-Performanceeffekts.

Alle 5 Media Exit 0, Core Exit 1 am regulären Testende, je genau ein Disconnect nach 20,010–20,128 s ab Video-Workerstart; IPC epoch 1 ab Erstverbindung erhalten. Beide Generationen 1, keine protokollierten XRuns/Recovery/Fehler, failure_seen=False, fortlaufende Analysezähler, Encoder durchgehend OFF/cycles=0/frames=0, keine protokollierten Motion-/Sound-Aktivierungen. Kamera erfolgreich geschlossen und recovery_final nach 20,450–20,570 s. Alle neun CSV-Prüffelder je Lauf pass, Cleanup laut Skript bestätigt; ohne periodische Diagnose kein separater worker_finished/cleanup_safe-Datensatz, Freigabe über Exit/Finalstatus und externe Skriptprüfungen beurteilt. Throttling 10/10 0x0, Konfiguration laut Skript unverändert. Ohne Diagnose keine quantitativen Max-Gap-, Ressourcen-, Clipping- oder ALSA-Pufferfüllungsdaten. Kein unabhängiger Nachweis der exakten installierten Commit-ID allein aus Versionsausgabe.

D4.3 bestanden im definierten Umfang: dynamischer Recovery-Standard auch ohne Diagnose auf Zielhardware bestätigt. D4a/D4c/D4b.2 bleiben vorherige Teilnachweise, D4b (1 s) bleibt dokumentierter Stressbefund mit einem Xrun und erfolgreicher Recovery; konkrete Ursache ungeklärt. Startdiagnose D0–D4 im vorgesehenen Entwicklungsumfang abgeschlossen, keine vollständige R20/T17-Abnahme und kein Langzeitnachweis. Nächster Schritt D5: kontrollierte Ereignissteuerung, Encoderlast und VOX bei vorgesehenem Mikrofonabstand; D6–D8 offen. Keine Code-, Parameter- oder Wire-Änderung, kein Merge/Deployment, keine Produktfreigabe.


## 17. D5 – Ereignis-/Encoderlastprüfung (06.12.2026)

Archiv babycam-D5.80kly6ov.tar.gz: 48 Dateien, 6 ausgeführte Teiltests (D5a–e, D5g), D5f.1 und D5f.2 übersprungen; 6 Media-/6 Core-Logs, 12 Throttling-Messungen, je Phasen-/Marker-/Bedienerdaten, Summary und Completion. Abstand 50 cm, Umgebung laut Nutzer „am Kinderbett“, kein Nachweis der physischen Reize aus den Logs. Alle ausgeführten Tests -55 dBFS, 30 s Hold, Konfiguration unverändert. Zeitraum 14:56–15:08. Script Exit 1, planned=8, completed=6, passed=1 (streng nach Phasenkriterien). Alle 6 Media Exit 0, Core Exit 1 am regulären Ende, je ein Disconnect, IPC epoch 1 ab Verbindung, beide Generationen 1, keine XRuns/Recovery/ERROR-Meldungen, finale Faults null, failure_seen=False, beide Worker finished/cleanup_safe in allen Läufen. Alle Startfreigaben motion_healthy (3108,984–3141,048 ms). 12/12 Throttling 0, Clipping 0. Keine Rohmedien.

| Test | Phasen bestanden/gesamt | Zyklen | Frames über Generation | Befund |
|---|---:|---:|---:|---|
| D5a | 1/1 | 0 | 0 | 30 s Ruhe, keine beobachteten Motion-/Sound-Ereignisse, OFF |
| D5b | 1/3 | 1 | 709 | Motion bereits vor Audio-MONITORING, HOLD beim ersten gemeinsamen MONITORING, Encoder in Baseline ACTIVE; keine beobachtete Motion-Aktivierung im vorgesehenen Bewegungsfenster, kein isolierter Nachweis; Nachlaufende/Stop korrekt |
| D5c | 0/3 | 1 | 1399 | HOLD/Encoderstart schon in Baseline, Sound-only beobachtet, aber bereits ACTIVE; wiederholte Motion-Aktivierungen in Ruhe; kein OFF vor regulärem Testende |
| D5d | 3/5 | 1 | 1618 | Motion-only startet Encoder; Sound-only verlängert laufenden Hold, kein neuer Zyklus; danach zusätzliche Motion-Ereignisse verhindern isolierte Nachlaufendprüfung |
| D5e | 1/7 | 3 | 3226 | Drei tatsächliche Zyklen, aber nicht je geplantem Reiz; keine beobachteten Sound-Aktivierungen, zusätzliche Motion im Nachlauf, dritter Start erst in letzter Ruhephase; dritter regulärer Stop nicht nachgewiesen |
| D5g | 2/3 | 1 | 3604 | Lastphase 98 % ACTIVE (Anlauf), danach durchgehend aktiv bis Nachlaufende; 24,998 fps / 10,001 Analysen/s / 49,996 Audioblöcke/s; Motion und Sound statt Motion-only; technisch Lastprüfung bestanden |

Rohlogabgleich: D5b Media Motion=True bereits 14:57:34,083 bei Audio STARTING, Core beide MONITORING 14:57:36,044 mit HOLD 28,51 s, Encoder ACTIVE 36,359; während geplantem Bewegungsfenster 14:57:46–52 keine Motion-Aktivierung beobachtet. Core IDLE 14:58:04,576, OFF 05,096. D5c Core HOLD ab 14:58:56,724, ACTIVE 57,037, Sound-only bei 14:59:09,149 (bereits aktiver Encoder); zusätzliche Motion bis 14:59:48,692 und ACTIVE bis Testende. D5d Motion-only 15:00:37,801, Encoder ACTIVE 38,121 (+320 ms ab beobachtetem Core-Ereignis), HOLD 15:00:56,331 mit 14,70 s Rest; Sound-only 15:00:59,983 setzt Hold auf 30 s, kein Neustart. Script hold_extension_s=20,4 umfasst auch weitere Motion im zweiten Reizfenster; nicht als reine Sound-Verlängerung interpretieren. D5e OFF 15:03:03,833 und 15:04:28,367; dritter ACTIVE 15:04:29,201 nach erneuter Motion im Nachlauf; OFF erst im Cleanup. D5g ACTIVE 15:05:44,720 bis STOPPING 15:08:08,933, OFF 09,250; ca. 117,6 s ACTIVE im 120-s-Lastfenster. Sound-Aktivierung zusätzlich in Lastphase, nicht als Fehlalarm bewertbar. Keine exakte physikalische Reizlatenz aus Zustandslogs.

| Metrik | Gesamtmaximum bzw. Minimum |
|---|---:|
| Audioempfang max. (ms) | 33,077 |
| Audiofertigstellung max. (ms) | 35,234 |
| Bewegungsanalyse max. (ms) | 216,612 |
| Encoder-PTS max. (ms) | 40,022 |
| System-CPU max. % | 43,00 |
| Media-CPU max. % eines Kerns | 101,15 |
| Media-RSS max. KiB | 65980 |
| MemAvailable min. KiB | 182836 |
| Swap max. KiB | 0 |
| Temperatur max. °C | 46,160 |

Alle 6 Läufe erfüllen die protokollierten Ressourcen-/Analyseziele; keine Aussage über Langzeitlast oder Netz-/Opus-Übertragung. 10556 H.264-Frames über alle 7 Zyklen. D5g Lastziel technisch bestätigt, strenge Ereignistrennung nicht erfüllt. D5 insgesamt teilweise bestanden. Keine Erklärung für unerwartete Motion-Meldungen ohne kontrollierte Szene/Referenz; tatsächliche Bewegung, Licht-/Belichtungsänderung, Rauschen etc. sind Hypothesen, kein Beweis eines Detektorfehlers. Empfohlen: Vor Beginn der nächsten Reizphase beide MONITORING UND IDLE/OFF bei 10 s ruhiger Baseline nachweisen, bei erneuten Ereignissen Wartezeit zurücksetzen (mit begrenztem Timeout, kein stilles Wegfiltern); feste Kamera/statische Beleuchtung, gezielt geräuschlose Bewegung bzw. Geräusch außerhalb Bild, tatsächliche Durchführung dokumentieren. D5b/c/d/e gezielt wiederholen; bei weiter unerwarteter Motion numerische Motion-Diagnose separat planen, keine ungeprüfte Schwellenanhebung. D5a und technische D5g-Lastprüfung müssen nicht allein wegen der nicht eindeutigen Ereignistrennung erneut durchgeführt werden, sofern Bedingungen unverändert bleiben.

Nutzerentscheidung 06.12.2026: bestehende VOX-Empfindlichkeit -55 dBFS beibehalten, Vergleich mit -57 dBFS entfällt; bedarfsabhängige Anpassung nach späterer praktischer Erfahrung. D5f.1/f.2 nicht durchgeführt, kein Nachweis für zuverlässige leise Lautäußerungen oder Unterdrückung von Atmen/Rascheln bei 50 cm. Bestehende Anforderung R09/R10 bleibt bestehen, praktische Kalibrierung zurückgestellt, keine Produkt-/Einsatzfreigabe. Der lokale konfigurierte Wert -55 bleibt unverändert; keine Änderung des im Code hinterlegten Fallbacks oder der VOX-Logik. D6–D8 offen. Nur Dokumentation, keine Code-/Konfigurations-/Wire-Änderung, kein Merge/Deployment.


Nutzerentscheidung 06.12.2026 – D5 vorläufig beendet: Die beobachtete technische Encoderstabilität genügt für die Fortsetzung der Entwicklung. Keine Wiederholung D5b/c/d/e (D5.2) oder D5f in dieser Phase. Bestehende Motion-Parameter und lokal konfigurierte VOX-Schwelle -55 dBFS unverändert; Anpassung der Auslöseempfindlichkeit bei Bedarf anhand späterer praktischer Erfahrungen nach sicherer Produktvalidierung. D5a und technische D5g-Lastprüfung bestanden; übrige Ereignisprüfungen behalten ihren tatsächlich erreichten Teilstatus, Empfindlichkeits-/Fehlalarmnachweis zurückgestellt, nicht bestanden erklärt. R09/R10/R20 unverändert, keine vollständige Abnahme oder Einsatzfreigabe. Nächster Entwicklungsschritt D6 (IPC-/Recovery-Randfälle), danach D7/D8. Nur Dokumentation; keine Code-/Konfigurationsänderung, kein Merge/Deployment.


## 18. D6 – erster Testversuch und Runner-Korrektur (06.12.2026)

Archiv babycam-D6.udt0siyo.tar.gz: elf Dateien, nur D6a begonnen, planned=8/completed=1/passed=0, script_exit=1/unsafe_abort=true, Konfiguration unverändert. Media 15:28:02,396 initialer Video-Worker, motion_healthy nach 3100,128 ms, beide MONITORING Media 15:28:07,556, Core 07,595. Zehn Sekunden IDLE/OFF laut Marker 17,854 bestätigt. Abbruch vor Audio-SIGTERM wegen „arecord-Identitaet nicht bestaetigt“. Kein Audio-SIGTERM-Marker; keine Medienfehlerinjektion/Recovery/Xrun. Regulärer Media-SIGTERM 18,094, Kamera geschlossen 18,621, final 18,624: beide Generationen 1, 148 Analysen, 628 Audioblöcke, Encoder OFF/0 Zyklen, failure_seen=False, beide finale Worker finished/cleanup_safe true, kein Clipping. Media Exit 0, Core Exit 1 am Ende; Throttling vorher/nachher 0x0. Audioempfang max. 23,637 ms, Fertigstellung 23,478 ms, Analyse max. 207,781 ms. CSV cleanup_safe=false bezeichnet in ursprünglichem Runner die globale Fortsetzungssicherheit, nicht fehlgeschlagene Hardwarebereinigung. D6a nicht durchgeführt, D6b–f nicht begonnen, kein Recovery-Fehler nachgewiesen.

Runner-Inspektion: ursprüngliche Prüfung verlangt aufgelösten /proc/PID/exe-Basisnamen exakt arecord. Bei Symlink zu gemeinsamem ALSA-Binary (z. B. aplay) kann dies trotz korrektem Aufnahmeprozess scheitern; konkreter fehlgeschlagener Teilcheck aus Archiv nicht eindeutig identifizierbar. Korrigierter separat bereitgestellter Runner test_D6_r2.sh vergleicht Dateiidentität (Device/Inode) des über PATH gefundenen arecord mit /proc/PID/exe, prüft zusätzlich unveränderte Prozessstartzeit, UID, direkten Parent, eindeutigen Kindprozess, comm, vollständige erwartete ALSA-Argumente, lebenden Media-Prozess und pidfd; bei Abweichung kein Signal, differenzierte Marker. CSV trennt Cleanup von Fortsetzungssicherheit. Bash-Syntax, Parser-/Identitäts-Selbsttest mit abweichendem Symlink-Ziel und Negativfällen sowie echter /proc-/pidfd-Test an eigenem harmlosen Testprozess bestanden; auf Pi noch offen. Erst D6a isoliert wiederholen, nach Auswertung restliche Fälle. Keine Änderung der Medienimplementierung, keine neue Betriebsfreigabe.


## 19. D6a – Audio-EOF aus Standby, Runner r2 (06.12.2026)

Archiv babycam-D6.ytpavws3.tar.gz: elf Dateien, D6a isoliert, planned/completed/passed=1/1/1, script_exit=0, unsafe_abort=false, config_unchanged=true. Beide Versionsausgaben 0.2.1.dev0; keine unabhängige Commit-ID. Settings: dynamic implizit, 80 ms, 4 s Timeout, -55 dBFS, 30 s Hold, 2 s Motion-Warmup. Alle zwölf automatischen Prüfkriterien bestanden. Runner r2: audio_identity_check für PID 1377, Parent 1363, generation 1, executable=aplay, alle acht Teilchecks true (parent, same_start, uid, comm, binary, argv, media_alive, unique_child); Audio-SIGTERM erfolgreich. Abweichender tatsächlicher Binary-Name belegt, korrigierte Identifikation auf Zielhardware bestätigt. Vorheriger Abbruch dadurch plausibel erklärt.

Startfreigabe motion_healthy nach 3118,391 ms; beide MONITORING Media 15:33:35,113, Core 35,137. Zehn Sekunden IDLE/OFF vor Signal laut Marker 45,397. Signal 15:33:45,643426+01:00; Zeitdifferenzen ab diesem Marker (Logauflösung 1 ms, gerundet):
- ALSA-EOF-Fehlerlog +30 ms, BACKOFF +52 ms, Media DEGRADED +53 ms, Core DEGRADED/FALLBACK +133 ms; Video MONITORING gen 1.
- Angewandte Videofreigabe +258 ms, Encoder STARTING +310 ms, ACTIVE +413 ms (cycle 1, 2 Frames); Audiofreigabe false.
- Audio gen 2 RESTARTING +1,079 s, Backoff ab Fehlerbeobachtung 1,027 s (Mindestwert 1 s eingehalten). Alte Generation 628 Blöcke, fault audio_worker_error, worker_finished/cleanup_safe true vor Wiederanlauf.
- Audio HEALTHY +3,130 s, beide MONITORING Media +3,131 s, Core +3,146 s mit RECOVERY_HOLD 29,98 s; angewandte Audiofreigabe +3,285 s.
- Core IDLE 15:34:18,806 (30,017 s nach Core RECOVERY_HOLD), Media beide Freigaben false 18,842, STOPPING 18,893, OFF 19,302 (496 ms nach Core IDLE), beide Analysen weiter gesund. Weitere fünf Sekunden IDLE/OFF bestätigt. Regulärer Media-SIGTERM 24,498; Core-Disconnect 24,529; Kamera geschlossen 24,974; recovery_final 24,979. Media/Core Exit 1 erwartungsgemäß.

Video gen 1, IPC epoch 1 bis regulärem Testende, keine weiteren Fehler oder XRuns, keine Motion-/Sound-Aktivierungen in beobachteten Zuständen, genau ein Encoderzyklus mit 822 H.264-Frames, 536 Bewegungsanalysen final. Audio gen 2 final 1888 Blöcke (gesamt 2516), kein Clipping, beide finale Faults null, beide Worker finished/cleanup_safe true. failure_seen=True aufgrund des gezielten Audiofehlers. Beide Throttling-Messungen 0x0. Kein neuer Videoworker/Encoderneustart nach Audio-Recovery. Rückfallbetrieb aus Standby und reguläres Nachlaufende belegt; kein physischer Mikrofondefekt oder tatsächliches Audioencoding/Netzstreaming getestet.

| Metrik | D6a |
|---|---:|
| Audioempfang max. über beide Generationen (ms) | 22,703 |
| Audiofertigstellung max. (ms) | 24,678 |
| Kameraempfang max. (ms) | 90,338 |
| Bewegungsanalyse max. (ms) | 221,220 |
| Encoder-PTS max. (ms) | 40,022 |
| Encoder-Empfang max. (ms) | 47,003 |
| System-CPU max. % | 38,14 |
| Media-CPU max. % eines Kerns | 101,06 |
| Media-RSS max. KiB | 65944 |
| MemAvailable min. KiB | 190796 |
| Swap max. KiB | 4340 |
| Temperatur max. °C | 41,318 |

D6a bestanden im definierten Umfang, Runner r2 auf Zielhardware für diesen Fall bestätigt. D6b–f mit demselben Runner als Nächstes ausführen; D6g getrennt softwarebasiert. D5 bleibt gemäß Nutzerentscheidung vorläufig beendet. Keine Programm-/Konfigurationsänderung, kein Merge/Deployment oder Betriebsfreigabe.


## 20. D6b–f – Hardware-Randfallprüfung mit Runner r2 (06.12.2026)

Archiv babycam-D6.8zkouham.tar.gz: 49 Dateien, 7/7 Teiltests, 99/99 automatische Prüfungen, script_exit=0, unsafe_abort=false, config_unchanged=true. Acht Media-Prozesse (zwei bei D6f.2), sieben Core-Prozesse, acht motion_healthy-Startfreigaben (3100,121–3125,215 ms). Dynamic implizit, 80 ms, 4 s Starttimeout, -55 dBFS, 30 s Hold, 2 s Motion-Warmup; 0.2.1.dev0 laut Versionsausgabe, keine unabhängige Commit-ID. 14/14 Throttling 0x0, keine ungeplanten XRuns, Clipping 0. Alle 16 finalen und 12 Restart-Datensätze worker_finished/cleanup_safe true. Acht absichtlich per SIGTERM beendete eigene ALSA-Prozesse (D6c/d), acht Identitätsprüfungen erfolgreich; fünf zusätzliche Pfadfehler durch Laborinjektionen (D6b/e/f.1). Media Exit 1 bei den fünf Läufen mit injizierten/gezielten Fehlern, 0 bei den drei fehlerfreien Media-Läufen; Core jeweils Exit 1 am regulären Testende. Kein unerwarteter Fehler, D6d finaler Audiofault absichtlich bestehen geblieben. Keine Aufnahmen, kein tatsächliches Opus-/Netzstreaming.

D6b (12/12): Video-Injektion 15:39:52,234, Audio +3 ms, Media FAILED und beide Freigaben false +7 ms, Core FAILED +51 ms. Video gen 2 startet +1,037 s, Audio gen 2 +1,149 s; Audio HEALTHY +3,214 s, logische Audiofreigabe +3,369 s bei Video RECOVERING, Video HEALTHY +3,626 s, Core MONITORING +3,636 s, Encoder ACTIVE +3,887 s. IPC epoch 1 durchgehend ab Erstverbindung, Core IDLE 15:40:25,952, Encoder OFF 26,459 (+507 ms), 748 Frames. Beide Analysen gesund. Totalausfall und unabhängige Wiederfreigabe im lokalen Labor bestätigt.

D6c (15/15): erster Audio-SIGTERM 15:40:43,844, BACKOFF 43,851, gen 2 RESTARTING 44,881 (+1,030 s ab BACKOFF), HEALTHY 46,934. retry_budget_reset 15:41:46,946 (+60,012 s ab HEALTHY). Zweiter Audio-SIGTERM 15:41:52,338 nach >65 s gesunder Analyse; BACKOFF 52,403 mit retry_count=0, gen 3 RESTARTING 53,430 (+1,027 s), HEALTHY 55,485. Video gen 1 und IPC epoch 1 durchgehend erhalten, zwei reguläre Encoderzyklen mit zusammen 1645 Frames. Budgetreset und erneute erste Backoff-Stufe bestätigt.

D6d (19/19): fünf Backoffs 1,040/2,013/4,042/8,011/16,039 s (ab jeweiliger Fehlerbeobachtung bis RESTARTING). Sechs gezielte ALSA-EOFs, jede neue Audiogeneration zunächst HEALTHY; kein Budgetreset zwischen Fehlern. Sechster SIGTERM 15:43:26,953; EXHAUSTED 27,025 mit retry_count=5, Audio gen 6, Video gen 1 MONITORING, IPC epoch 1, Audiofreigabe false/Video true. Von erster EXHAUSTED-Statusmeldung 27,026 bis letzter 52,105 (+25,079 s): Videoanalysen 482→733 (+251), Encoderframes 1085→1712 (+627), Audioblöcke konstant 119. Kein siebter Audioworker/keine verbleibende arecord-Instanz laut Runner. Encoder ein Zyklus, 1717 Frames insgesamt, OFF bei Cleanup. Audio fault audio_worker_error bleibt absichtlich bestehen; trotzdem alle Cleanup-Nachweise true. Begrenzung auf fünf Wiederanläufe sowie fortlaufender lokaler Video-Rückfall in beobachtetem Zeitraum bestätigt.

D6e (14/14): vorbereitende Audioinjektion 15:44:19,224, Audio gen 2 HEALTHY 22,328, beide Freigaben true 22,484; Video ACTIVE. Core SIGSTOP 15:44:42,374492. Video-Injektion 44,218 (+1,844 s), Videofreigabe false bei 44,221, Encoder OFF 44,683. IPC DISCONNECTED 45,391 (+3,017 s nach SIGSTOP; beobachtete Logzeit, nicht exakte Lease-Ablaufzeit), beide Freigaben false. Video gen 2 HEALTHY 47,798, bleibt OFF ohne IPC. SIGCONT 50,375025 (Pause 8,001 s), Core UNKNOWN 50,377, CONNECTED 50,889 (Media 50,892 epoch 2, beide Freigaben zunächst false); beide angewandten Freigaben true 50,996, Encoder ACTIVE 51,100 (+725 ms nach SIGCONT). Kein autonomer Encoderstart bei bereits gesunder Kamera, Wiederfreigabe erst nach Reconnect. Core IDLE 15:45:17,878, Encoder OFF 18,373. 1291 Frames über beide Videogenerationen, Audio gen 2 nach vorbereitendem Fehler unverändert während Video-Recovery. Wichtig: Encoderstopp zunächst durch Videofehler, daher kein isolierter Nachweis der physischen Encoder-Abschaltlatenz allein durch Lease-Ablauf; Widerruf beider Freigaben und kein Neustart ohne IPC direkt beobachtet.

D6f.1 (11/11): Audio-Injektion ohne Core 15:45:45,121, gen 2 HEALTHY 48,209, Encoder OFF/Freigaben false/epoch 0 bis Verbindung. Core gestartet 48,366, Media CONNECTED epoch 1 49,339, beide Freigaben 49,442, ACTIVE 49,596. Encoder OFF 15:46:18,688, 718 Frames. Keine autonome Freigabe trotz Fehler und Recovery ohne Core.

D6f.2 (16/16): Media PID 1600 regulär beendet (SIGTERM 15:46:35,664, final 35,967, sicherer Cleanup, Exit 0). Core PID 1615 unverändert; UNKNOWN 35,736. Neuer Media PID 1616 am selben Socket, Startmarker 36,571; Core CONNECTED 41,290 (+5,554 s ab UNKNOWN), beide MONITORING 43,148 (+7,412 s). Neue Media-Instanz beginnt beide Generationen 1, epoch 1 lokal zum neuen Prozess, kein generationsübergreifender globaler Epoch-Zähler. Beide Encoder durchgehend OFF. Kein autonomes Encoding oder Übernahme alter Statusdaten beobachtet. Reconnect aus Standby bestätigt; Neustart bei ACTIVE nicht Bestandteil dieser Teilprüfung.

D6f.3 (12/12): IPC-v3-Probe 15:47:05,098 laut Marker ohne Statusantwort abgewiesen, Media epoch 1 DISCONNECTED mit beiden Freigaben false. Gültiger v4-Core gestartet 06,105, Core CONNECTED/MONITORING 07,071, Media epoch 2 CONNECTED 07,103; OFF/Freigaben false. Kein Downgrade; v4 bleibt funktionsfähig.

| Gesamtmetrik D6b–f | Messwert |
|---|---:|
| Frames über alle Generationen | 6119 |
| Audioanalyseblöcke | 17775 |
| Bewegungsanalysen | 4334 |
| Audioempfang max. (ms) | 80,246 |
| Audiofertigstellung max. (ms) | 81,120 |
| Kameraempfang max. (ms) | 90,853 |
| Analyse max. (ms) | 221,058 |
| Encoder-PTS max. (ms) | 40,017 |
| Encoderempfang max. (ms) | 47,631 |
| System-CPU max. % | 44,55 |
| Media-CPU max. % eines Kerns | 101,18 |
| Media-RSS max. KiB | 67568 |
| MemAvailable min. KiB | 175348 |
| Swap max. KiB | 3700 |
| Temperatur max. °C | 47,774 |

Audioempfangsmaximum in D6e geringfügig über nomineller 80-ms-Pufferdauer, kein Xrun; Python-Empfangsabstand nicht gleich ALSA-Pufferfüllung. Keine neue Grenzwert-/Pufferänderung abgeleitet. D6a–f Hardwareprüfungen im definierten Umfang abgeschlossen, zusammen 111/111 automatische Prüfungen inkl. D6a. D6g getrennt softwarebasiert: frühere CI-Nachweise vorhanden (229 Tests je Python-Version); erneute gezielte Ausführung und zusätzliche Initialisierungsfälle noch offen. Keine echte Hardwareblockade erzeugt; physische Fehler, Langzeitbetrieb, tatsächliches Audioencoding/Netz/Empfängeralarm, vollständige R20/T17-Abnahme offen. D5 bleibt vorläufig beendet. Nächster Schritt D6g, danach D7. Nur Dokumentation, keine Code-/Konfigurationsänderung, kein Merge/Deployment oder Betriebsfreigabe.


## 21. D6g – softwarebasierte Recovery-Randfälle (06.12.2026)

Zehn zusätzliche Testfälle in child-client/tests/test_recovery.py (Commit 4da5c62, Testaufbaukorrektur eb647e0). Keine Änderung am Laufzeitcode. Reale Kamera-/Audio-Worker mit ausschließlich simulierten Geräteobjekten, Fake-Clock für Supervisor und IPC-Bridge. Abgedeckt:

- Kamerakonfiguration schlägt dauerhaft fehl, erfolgreiches Geräte-Cleanup: sechs Öffnungsversuche (Initialstart + fünf Wiederanläufe), Backoffs 1/2/4/8/16 s, kein MONITORING oder recovered_at, anschließend EXHAUSTED; keine siebte Öffnung.
- Kamerakonfiguration mit fehlschlagendem Close sowie ALSA-Quellenöffnung ohne Cleanup-Nachweis: BLOCKED, keine weitere Öffnung, Cleanup-Fehler sichtbar. Threadstart-Ausnahme ebenfalls BLOCKED.
- Cleanup-Barriere: Worker-Ende allein bzw. Cleanup-Flag allein reicht nicht aus; BLOCKED bleibt auch bei verspäteter Bestätigung erhalten.
- Reconnect: alte IPC-Epoch kann weder OFF-Abgleich bestätigen noch Freigaben ändern oder neue Sitzung trennen; neuer Abgleich erforderlich.
- Frische Gesamtpublikation mit isoliert veraltetem Audio- bzw. Videostatus: betroffene Freigabe widerrufen, gesunder Pfad verfügbar, Core DEGRADED; frische Daten allein erteilen keine neue Freigabe. Veralteter Gesamtstatus: beide Freigaben widerrufen, Core UNKNOWN.
- Bestehende Regressionen für Generationswechsel, veraltete Generationsanfragen, Lease-Ablauf, Rückfall und Budgetreset erneut ausgeführt.

Erster CI-Lauf 47663592076: 238/239 je Python-Version, ein Testaufbaufehler bei isoliert veraltetem Audiostatus: 0,5 s Fortschritt der Fake-Clock machte auch die vorherige Videopublikation älter als die 350-ms-Analysegrenze; korrektes konservatives Widerrufen beider Freigaben. Test korrigiert auf 0,1 s Fortschritt und gezielt veraltetes Einzelalter, ohne Änderung an Prüfgrenzen oder Laufzeitlogik. Zweiter CI-Lauf 47663706659 für eb647e0 vollständig erfolgreich: Python 3.11 239/239 (19,20 s), Python 3.13 239/239 (19,42 s); Ruff-Lint und Formatprüfung 67/67 Dateien bestanden. Zehn zusätzliche Tests gegenüber D4.3 (229).

D6g bestanden im definierten Softwareumfang. D6a–f Hardwareprüfungen zuvor bestanden (111/111 automatische Prüfungen). D6 damit im vorgesehenen lokalen Laborumfang abgeschlossen. Keine physische Blockade/nativer Gesamtausfall getestet, keine tatsächliche Opus-/Netzübertragung, kein vollständiger R20/T17- oder Produktsicherheitsnachweis. D5-Empfindlichkeitsvalidierung bleibt zurückgestellt. Nächster Schritt D7: beaufsichtigter 30-min- und danach 2-h-Dauerlauf mit bestehender Konfiguration (dynamic/4 s/80 ms, lokale VOX-Schwelle -55 dBFS), Ressourcen-/Fortschrittstrends und Cleanup. Keine Neuinstallation für D7 allein wegen D6g erforderlich. Kein Merge/Release/Deployment.


## 22. D7b – zweistündiger Dauerlauf unter Haushaltsbedingungen (06.12.2026)

Neun Einzeldateien statt Runner-Archiv: beide Versionsausgaben 0.2.1.dev0, config-check.log, settings.json, media.log (24585 Zeilen), core.log (6330 Zeilen), markers.json, throttled-before.txt, throttling.csv. D7-r1, ausgewählt D7b 7200 s, Media-Duration 7260 s; dynamic, 80/20 ms, -55 dBFS, 30 s Hold, 4 s Timeout, 2 s Motion-Warmup. Keine unabhängige Commit-ID. Laut Nutzer Haushaltsbetrieb ohne festgelegte Reiz-/Ruhephasen. D7a separat nicht belegt; die erste halbe Stunde des D7b-Laufs enthält jedoch durchgehende stabile Analyse.

Media initialer Video-Worker 16:09:56,424; Kamera gestartet 16:09:58,043; dynamische Audiofreigabe nach Timeout 4000,343 ms, Video STARTING/reason null. Erste Kameradaten nach 1934,491 ms; Video MONITORING kurz nach Audiofreigabe 16:10:00,545. Beide MONITORING Media 16:10:02,494 und Core 02,568. Messstart laut Marker 16:10:02,587, geplantes Ende 18:10:02,587; letzter gesunder Media-Status 18:10:54,125, Core 54,198, Disconnect 56,523 am Ende der Media-Laufzeitreserve. Kamera geschlossen 18:10:57,361, recovery_final 57,366. Keine zusätzlichen Recovery-Generationen oder protokollierten XRuns/ERRORs, beide gen 1, IPC epoch 1 ab Erstverbindung, 3191 Media- und 3163 Core-MONITORING/CONNECTED-Statusmeldungen, failure_seen=False, beide final worker_finished/cleanup_safe true und Fault null, Encoder OFF.

| Messgröße | Ergebnis |
|---|---:|
| Audioanalyseblöcke gesamt | 362799 |
| Bewegungsanalysen gesamt | 72586 |
| H.264-Frames kumuliert | 159748 |
| Encoderzyklen | 40 |
| Audio-/Videoanalyserate im 7200-s-Fenster (Hz) | 50,000146 / 9,999919 |
| 60-s-Intervalle Audio/Video | je 118, alle innerhalb ±10 % |
| Audio-/Videoanalyserate min–max (Hz) | 49,9835–50,0132 / 9,9829–10,0175 |
| Encoder-ACTIVE-Bildrate (abgetastete Intervalle) | 25,000123 fps (6288,289 s / 157208 Frames) |
| Encoderframes im nominalen Messfenster | 158395 zwischen erster/letzter periodischer Probe |
| Encoderanteil im Messfenster (aus Frames/25 fps geschätzt) | 88,0 % |
| Audioempfang/Fertigstellung max. (ms) | 28,452 / 28,580 |
| Kameraempfang/Analyse max. (ms) | 68,240 / 257,397 |
| Encoder-PTS/Empfang max. (ms) | 40,069 / 48,900 |
| Clipping | 1 Sample erstmals 16:48:23,286, danach unverändert |
| System-CPU max./Median % | 42,31 / 19,06 |
| Media-CPU max./Median % eines Kerns | 90,33 / 66,12 |
| Media-RSS max. KiB | 65852 |
| MemAvailable min. KiB | 190592 |
| Swap max. KiB | 0 |
| CPU-Temperatur max./Median °C | 54,230 / 52,616 |

39 reguläre Encoder-OFF-Übergänge während des Betriebs, letzter Zyklus beim Cleanup beendet; längste beobachtete ACTIVE-Phase 1613,94 s. 1038 beobachtete Sound-Aktivierungen, keine Motion-Aktivierungen im Core, kein kontrollierter Empfindlichkeitsnachweis. Erste 30 Minuten Audio 49,99978 Hz, Video 9,99962 Hz. 7251 Ressourcendatensätze; erste/letzte 5 min des Messfensters nach 60 s Einschwingen: Media-RSS Median 65568→65840 KiB (+272 KiB), MemAvailable 203768→206766 KiB, Swap 0→0, Temperatur 46,16→51,54 °C. Kein kritischer Speicher-/Temperaturanstieg, kleiner Leak nicht ausgeschlossen.

Runner-Abschluss nicht nachgewiesen: markers.json endet mit measurement_start, keine Ereignis-/Endmarker, throttling.csv enthält nur before=0x0, keine Folge-/Endmessungen, keine summary/completion, kein tar.gz. r1 hätte spätestens nach 60 s weitere Marker und Throttling-Abfragen geschrieben und bei normalem Ende/abgefangener Ausnahme archiviert. Media/Core als separate Sessions laufen mit eigenen Zeitlimits weiter; abrupter Runner-Abbruch oder blockierter Runner plausibel, Ursache nicht belegt (z. B. SSH-/Sessionende, externes Signal, OOM, blockierte Ausgabe; keine Systemlogs vorgelegt). Die gesunden Medienlogs und vollständigen finalen Worker-Datensätze sprechen gegen einen Medienabsturz. Keine Aussage über Exitcodes, Runner-Überwachung nach Messstart, externen Prozess-/Socketbestand, unveränderte Konfiguration am Ende oder Throttling nach Start. Nachträgliche Rohlog-Auswertung als separates Archiv babycam-D7b-reconstructed.tar.gz mit unveränderten Originalen, abgeleiteten CSV/JSON-Daten und explizit fehlenden Nachweisen; kein rekonstruierter Original-Abschluss.

Bewertung: zweistündige lokale Medien- und Encoderstabilität unter natürlicher hoher Last bestätigt; formaler D7-Runner-Test nicht vollständig bestanden/abgeschlossen (fehlende Abschluss-/Throttling-Nachweise, nicht kontrollierte Reize, Clipping 1 statt 0). D7a nicht separat ausgeführt. Empfohlen: fehlenden Throttling-Nachweis soweit noch möglich im selben Boot und Kernel-/Sessionlogs prüfen; keine Wiederholung von zwei Stunden allein wegen unregelmäßiger Reize erforderlich. Entscheidung zum D7-Abschluss nach Rückmeldung; Runner-Robustheit bei Sessionverlust, eigene Status-/Fehlerprotokollierung und natürlicher Lastmodus als Verbesserung offen. Keine Änderung der Medienimplementierung, Testparameter oder VOX-Schwelle. D8 und vollständige Produktvalidierung weiterhin offen. Keine Betriebsfreigabe, kein Merge/Deployment.


### D7b – Nachtrag und Entwicklungsabschluss (06.12.2026)

Nutzer bestätigt: SSH-Sitzung kurz nach Teststart geschlossen; damit ist der Verlust des nicht sessionunabhängig gestarteten Testcontrollers plausibel erklärt, nicht durch ein Signal-/Sessionprotokoll bewiesen. Media/Core liefen in separaten Sessions bis zu ihren Laufzeitlimits, wie die vollständigen Rohlogs zeigen. Nutzer meldet keinen durch Speichermangel beendeten Prozess. Nachgereichter Terminalnachweis: `uptime -s` = `2026-12-06 16:08:22`, `vcgencmd get_throttled` = `throttled=0x0`. Bootzeit liegt vor dem D7b-Start; im selben Boot keine aktuellen oder von get_throttled erfassten historischen Unterspannungs-/Frequenzbegrenzungs-/Throttling-/Soft-Temperaturflags. Keine periodischen Throttling-Messungen nachträglich erfunden. Exitcodes, Runner-Abschluss, End-Konfigurationshash und externer Socket-/Prozessbestand bleiben unbelegt. Ein Clipping-Sample bleibt Abweichung vom Null-Ziel. D7 als technische Dauerlaufprüfung für die Weiterentwicklung abgeschlossen (D7a nicht separat, D7b unter natürlicher Last); formaler Runner-Test nicht vollständig bestanden. Keine Wiederholung allein aufgrund der Sessionunterbrechung empfohlen. Bei künftigen Dauerläufen Controller und Ausgabe sessionunabhängig betreiben (z.B. tmux), expliziten SIGHUP-/Archivierungspfad testen. D8 auf separatem Aufgabenbranch; keine Betriebsfreigabe, kein Merge/Deployment.

D8a (06.12.2026): separater Branch feature/child-media-components auf PR-33-Basis 2c9dd88. Entwurf für getrennte Quellen-/Analyse-/Encoderzustände, selektive Recovery und explizit versionierte Freigaben; IPC v4 bleibt unverändert. CHILD_MEDIA_D8.md enthält Arbeitspakete D8a–e. scripts/check_d8.sh prüft GStreamer-/PyGObject-Verfügbarkeit und synthetischen Opus-Rundlauf ausschließlich lokal; Zielhardwaretest offen. Kein Runtime-Umbau, keine neue verbindliche Entscheidung, keine Betriebsfreigabe.
