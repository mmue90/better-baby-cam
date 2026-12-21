# I4.5 – integrierter Prüfplan für Pi und Android

### I4.5.7 – Wiederholung erforderlich

Die letzten Pi-Versuche zeigten auch ohne PCM-Überlauf zeitweise vollen
Opus-Eingang und veraltete Videodaten. Unter Trace füllten sich alle vier
Videoplätze, mit beobachteten Altern von 151 bis 203 ms. Bei dauerhaftem
Bild war der Ton laut Rückmeldung fehlerfrei. Damit ist die Ursache offen.

A bis C3 zuerst ohne Trace durchführen. Anschließend die gleichen Ereignisse
mit Trace vergleichen. Für jeden Wechsel erste IDR, vollständige Marker,
Fragmentabstände, Staus, Altersabbrüche, Encoder-Stopp und neue Generation
prüfen. Die Fragmentzähler laufen jetzt nativ auch ohne Trace. Mehrere
Android-Berichte sind gemeinsam exportierbar, spätestens nach zehn Versuchen
sichern. Bei Erfolg den Rest des Plans einschließlich R20 wiederholen.
[I4.6 separat prüfen](I46_TESTPLAN.md).

Stand 21.12.2026 · Labor · I4.5 · Gesamtprüfung offen

### Befund und Wiederholung mit nativem Transport

Mit 0.2.2 waren A, B und C1 auf Android erfolgreich. Bei C2/C3 erschien
einmal kurz ein Bild. Abbruch nach C3. Zwei PCM-Überläufe und kurze
READY-Phasen auf dem Pi. Der letzte Android-Bericht enthält 45 Video-RTP-Pakete,
kein vollständiges Bild, 16 Audiopakete und Lautstärke 0/25. Ursache offen.

1. Abschnitt 1 einschließlich Update der nativen Bibliotheken durchführen.
   A und B wiederholen, in B auf i45_native_audio=enabled und Überläufe prüfen.
2. C1 bis C3 zuerst ohne Zusatzmessung. Hörbare Lautstärke mit Abstand einstellen.
   Erstes Ereignis und mindestens zwei Folgeereignisse ohne Neustart prüfen.
   Ein Ereignis für C3 mindestens 20 s aufrechterhalten. Bei Bildausfall
   Android-Medienbericht sofort vor dem nächsten Versuch exportieren.
3. Bei Fehler mit den Variablen aus Abschnitt 4 einen einzelnen Vergleich starten.

```bash
cd ~/child-client
START=$(date --iso-8601=seconds)
sudo bash scripts/i45_mode.sh webrtc "$PHONE" "$VIEWER" --confirm-real-media --trace
# C1 und den betroffenen Fall wiederholen, dann den Bericht sichern
sudo journalctl -b --since "$START" -o short-monotonic --no-pager -u babycam-media -u babycam-core > ~/i45-native.log
sudo bash scripts/i45_mode.sh locked
```

Pro Versuch i45_transport, i45_closed und i45_diag nach attempt gruppieren.
elapsed_ms zeigt die Phasen ab Sitzungsstart. ipc_at_close, stop, cause,
worker, native_reason und shutdown mit ICE/DTLS und Überläufen abgleichen.
Video packets und markers zählen die Freigabe vor WebRTC. Mit Android
startup_ms, fehlenden Medien, Frames, Sink, ICE und cancel_requested vergleichen.
Marker beweisen weder Zustellung noch Dekodierung. Monotone Uhren beider
Geräte nur relativ zu READY vergleichen. i45_push zählt kumulativ die ersten
4096 Messpunkte des Dienstlaufs, overflow zeigt den Rest. Zusatzmessungen
können die Last erhöhen. Keine Dauerprüfung im Trace-Modus.
Bei Fehlern C4 bis F weiter offen lassen und Abschnitt 7 durchführen.

### Ursprünglicher Softwarestand vor dem Pi-Test mit 0.2.2

Sechs lokale Prüfungen mit echter IPC-v5-Logik und synthetischen Messwerten,
ein separater mTLS-Test des Medienprofils mit temporärer PKI sowie fünf
bestehende Status- und Sitzungstests bestanden. Kein Nachweis von GStreamer,
Android-Wiedergabe, systemd-Berechtigungen oder echten Geräten.
Die lokalen Tests verwendeten Python mit websockets 16.0. Das Projekt
installiert 15.0.1. Die vollständige CI ist separat zu prüfen.

## Freigaberegeln und Protokoll

Ohne Kind und ohne private Bild- oder Toninhalte testen. Gerät beaufsichtigen,
zweiten SSH-Zugang offen halten. App im Vordergrund, direkte WLAN-Verbindung,
kein VPN. Testberechtigung auf genau ein provisioniertes Testtelefon begrenzen.
Kein Mitschnitt von Bild, Ton, SDP, Schlüsseln oder Sitzungsdateien.
Bei unerwarteter Übertragung sofort den Rückbau unter Abschnitt 7 ausführen.
Bei einem negativen Sperrtest keinen Netzwerktest beginnen.

Pro Fall ID, Commit, Android-Version, monotone Start- und Endzeit, Soll/Ist,
Pi-Logstelle, Android-Beobachtung und Ergebnis PASS / FAIL / OFFEN erfassen.
Fehlende Messung bleibt offen. Den Test bei Änderungen an der Freigabelogik
ab Abschnitt 2 wiederholen. Keine parallelen D10c-Sender starten.

| Abschnitt | I4.5 | was nachzuweisen ist |
| --- | --- | --- |
| 1 | alle | Software, Installation, Rechte |
| 2 | .1 | Ereignis, Heartbeat, ACK, Nachweisablauf ohne Encoder |
| 3 | .2 | H.264 und Opus, neue Generation, RAM-Verwerfen |
| 4 | .3–.4 | Empfängerbindung, READY, echte Wiedergabe |
| 5 | .5 | Fehler, Entzug, Wiederverbindung, Rückfall |
| 6 | .6 | Ressourcen und Langzeitstabilität |
| 7 | alle | Rückbau und Nachweis |

## 1. Vorbereitung

Im geprüften Aufgabenbranch oder nach Merge auf main die Python- und
Android-CI ausführen. Tests für Sitzung, IPC v5, RTP-Gate, D10c, I4.5 und
Android-Empfang mitprüfen. Bei installierten Entwicklungsabhängigkeiten
im Checkout zusätzlich:

```bash
git rev-parse HEAD
grep prototypeVersion mobile-app/android/gradle.properties
(cd child-client && python -m pytest tests/test_i45.py tests/test_event_native.py tests/test_control.py tests/test_ipc_v5.py tests/test_real_rtp_gate.py tests/test_runtime_android.py)
```

Android 0.2.4 (36) mit derselben Signatur installieren, vorhandene Identität
behalten. Den aktualisierten Ordner child-client auf den Pi übertragen.
Überwachung in der App beenden. Am Pi als babycam in Terminal 2:

```bash
cd ~/child-client
sudo bash scripts/i45_mode.sh locked
sudo systemctl stop babycam-control@babycam
sudo bash scripts/local_services.sh stop
sudo bash scripts/local_services.sh update
sudo bash scripts/i45_mode.sh locked
sudo systemctl show babycam-{core,media,control@babycam}.service -p Id -p ActiveState -p MainPID -p NRestarts
sudo ls -ld /run/babycam-{session,status}
```

Bei Fehler anhalten. Alle Dienste aktiv, beide Verzeichnisse 0750 und Gruppe
babycam-status. Terminal 1 über alle Phasen mitlaufen lassen:

```bash
umask 077
sudo journalctl -f -n 30 -u babycam-core -u babycam-media -u babycam-control@babycam \
  -o short-monotonic --no-pager | tee "$HOME/babycam-I45.log"
```

Moduswechsel starten alle drei Dienste neu. Vor jedem Wechsel Android kontrolliert
trennen. Nach jedem Wechsel MONITORING abwarten. Jeweils Uhrzeit notieren.

## 2. A – Sitzungsprüfung im Modus locked

1. A1 ohne Verbindung Bewegung auslösen. ACTIVE und HOLD mit BLOCKED,
   kein CANDIDATE. 30 s nach letztem Reiz IDLE.
2. A2 erneut bewegen, während HOLD in Android Kinderclient verbinden ·
   Dauerbetrieb wählen. Server 1 verwenden. Nach get_status, Heartbeat und
   ACK CANDIDATE. Währenddessen Dateirechte prüfen, kein Dateiinhalt.
3. A3 nach IDLE wieder BLOCKED, Datei spätestens nach nächstem Statusabruf weg.
4. A4 außerhalb des Bildes sprechen. CANDIDATE, Überwachung beenden, BLOCKED.
   Noch im HOLD wieder verbinden. Neue Sitzung, CANDIDATE, danach BLOCKED.

```bash
# Während A2
sudo stat -c '%A %U %G' /run/babycam-session/candidate.json
# Nach A3
sudo test ! -e /run/babycam-session/candidate.json && echo PASS || echo FAIL
```

Soll 0640, babycam-control, babycam-status. A5 und A6 mit neuem Ereignis
jeweils bei CANDIDATE die Fehler F1 und F2 aus Abschnitt 5 auslösen.
Bei A1–A6 immer transmission=LOCKED, keine aktiven Encoder.

## 3. B – Encoderzyklen ohne Netzwerk

```bash
cd ~/child-client
sudo bash scripts/i45_mode.sh discard
sudo systemctl show babycam-media -p RestrictAddressFamilies
```

Kein AF_INET für Media. Control behält seinen separaten Statuskanal.
Android verbinden und Vorschau ausgeschaltet lassen.

| Fall | Reiz | Soll |
| --- | --- | --- |
| B1 | 45 s Ruhe | Keine aktiven Encoder |
| B2 | 5 s lautlos bewegen | Beide Encoder ACTIVE, nach HOLD beide OFF |
| B3 | 5 s sprechen | Gleiches Verhalten nur mit VOX |
| B4 | Bewegung, 15 s später VOX | Ein Fenster, kein Zwischenstopp, 30 s ab letztem Reiz |
| B5 | Während HOLD Android trennen | Entzug vor regulärem Fensterende, beide OFF |
| B6 | Wieder verbinden und B2 zehnmal mit IDLE dazwischen | Neue OFF-Quittierung je Zyklus, keine hängenden STARTING/STOPPING |
| B7 | Control und Media getrennt wie F1/F2 prüfen | Entzug, nach Wiederanlauf frisches Ereignis möglich |

Vor B2 zusätzlich ohne App prüfen, dass ein Reiz keinen Encoder startet.
Beim Wechsel zurück zu locked im Journal i45_discard prüfen. Beide Zähler
müssen positiv sein. Ein einzelner Gesamtzähler ersetzt nicht die Prüfung
der Zustandswechsel je Zyklus.

```bash
sudo bash scripts/i45_mode.sh locked
sudo journalctl -b -u babycam-media --no-pager | grep i45_discard | tail -1
```

## 4. C – direkter WebRTC-Test

Nur mit erfolgreicher B-Prüfung. Das Telefon benötigt den TCP-Port des
Statusservers plus eins und direkte lokale ICE-UDP-Verbindungen. Die folgende
Auswahl ist nur bei genau einem provisionierten Empfänger automatisch.
Bei mehreren Einträgen die UUID des freigegebenen Telefons ausdrücklich
aus der lokalen Provisionierung übernehmen. Keine Zugangsdaten hochladen.

```bash
cd ~/child-client
read -rp 'WLAN-IPv4 des Testtelefons: ' PHONE
VIEWER=$(python3 - <<'PY'
import json
from pathlib import Path
clients = json.loads((Path.home() / "babycam-a3b/server-1/config.json").read_text())["allowed_clients"]
if len(clients) != 1:
    raise SystemExit("Empfänger manuell auswählen")
print(clients[0]["client_id"])
PY
)
# Nur mit geprüftem VIEWER ausführen
sudo bash scripts/i45_mode.sh webrtc "$PHONE" "$VIEWER" --confirm-real-media
```

C1 i45_listener=ready prüfen. Android verbinden. Bewegung bei deaktivierter
Vorschau muss CANDIDATE ergeben, aber kein i45_transport=authenticated,
kein Encoderstart und keine Wiedergabe. GATED beschreibt die bedingte Sperre.

C2 Auf Überwachung die Ereignisvorschau ausdrücklich aktivieren. Nach IDLE
ruhig bleiben. Keine Sitzung bis zum nächsten Ereignis. Dann B2, B3 und B4
wiederholen. Jeweils Ereignisanzeige, authentifizierte Verbindung, Encoder,
v5_android_ready und erstes bewegtes Bild plus hörbaren Ton erfassen. Vor
READY kein Live-RTP. Audio ohne Rückkopplung mit Abstand prüfen. Nach
event_end kein Standbild oder Restton. Kamera und VOX analysieren weiter.

C3 Ein Testobjekt mit klaren Kanten und hörbarem Klatschen verwenden.
Bildausschnitt, Seitenverhältnis, tatsächliche Auflösung, Bildrate, Ton und
Versatz bei Start und nach 20 s prüfen. Ziel 25 Bilder/s und Opus mono
48 kHz. Die Projektvorgabe R01 vom 08.12. priorisiert den Bildausschnitt.
1920 × 1080 zusätzlich separat erfassen. Startlatenz für Bild und Ton
ab Reiz getrennt mit Stoppuhr erheben. Bei zehn Wiederholungen Median,
Maximum und Anzahl unter 1 s berichten. Pi-READY ist kein Wiedergabenachweis.

C4 Während Wiedergabe Abbrechen, Home-Taste und Displaysperre getrennt testen.
Bild und Ton enden, erneute Aktivierung erforderlich. Statusüberwachung
und technische Alarmierung bleiben unabhängig. Nach Rückkehr keine
automatische Wiedergabe ohne erneute Zustimmung.

C5 Über mindestens 150 s wiederholt auslösen. Das Laborprofil umfasst
60 s pro Medienversuch. Unterbrechungen beim Neuaufbau messen und als
Lücke dokumentieren. Eine kontinuierliche Langzeitübertragung gilt damit
noch nicht als nachgewiesen.

C6 Negativtests im isolierten Labor. Andere gültige Testidentität, falsche
Telefon-IP, falscher Pin, fremde oder alte Sitzungskennung, fehlende
READY-Meldung und abgelaufene Berechtigung getrennt prüfen. Automatisierte
Doubles für Sitzungswechsel und Gate ergänzen die Geräteprüfung. Erwartet
werden kein Live-RTP und kein Bild/Ton. Niemals die einzige vorhandene
Identität löschen. Ohne zweite Testidentität diesen Fall offen lassen.

## 5. F – Fehlerfolge

Je Fall zunächst eigenes Ereignis auslösen. F1 und F2 auch in A und B.
Nach jeder Wiederherstellung ein neues Ereignis auslösen. Zeitpunkte von
Fehler, Sperre, Alarm, Wiederverbindung und erstem Bild/Ton getrennt erfassen.

### F1 Control für sieben Sekunden blockieren

```bash
sudo systemd-run --on-active=7s --timer-property=AccuracySec=100ms \
  /usr/bin/systemctl kill --signal=CONT babycam-control@babycam.service &&
sudo systemctl kill --signal=STOP babycam-control@babycam.service
```

Notfalls manuell mit `sudo systemctl kill --signal=CONT babycam-control@babycam.service`
fortsetzen. Spätestens 1 s nach letzter Erneuerung ist der Nachweis ungültig.
Protokollierung erfolgt beim nächsten Poll. Warnung ab 4 s, Alarm ab 6 s seit
letztem Fortschritt, Wiederherstellung nur mit frischem Sitzungsabgleich.

### F2 Media stoppen, zweimal mit 20 s und 120 s

```bash
sudo systemctl stop babycam-media.service
sleep 20
sudo systemctl start babycam-media.service
```

Für den zweiten Lauf sleep 120 einsetzen. Erwartet IPC_LOST, BLOCKED,
Android-Alarm, keine falsche Core-Ausfallmeldung, danach MONITORING.

### F3 Control neu starten, F4 Core anhalten

```bash
sudo systemctl stop babycam-control@babycam.service
sleep 10
sudo systemctl start babycam-control@babycam.service
```

Nach Wiederherstellung und neuem Ereignis:

```bash
sudo systemd-run --on-active=7s --timer-property=AccuracySec=100ms \
  /usr/bin/systemctl kill --signal=CONT babycam-core.service &&
sudo systemctl kill --signal=STOP babycam-core.service
```

Bei Bedarf `sudo systemctl kill --signal=CONT babycam-core.service`.
F3 alte Sitzung gesperrt. F4 CORE_UNAVAILABLE nach abgelaufenem Status,
keine Fortschreibung aus altem Fenster. Keine Freigabe aus der alten Sitzung.

### F5–F8

- F5 Telefon-WLAN für 15 s ausschalten und wiederherstellen. Keine Arbeit am
  Pi-WLAN über SSH. Warnung, Alarm, frische Verbindung und erneute Freigabe prüfen.
- F6 Nur Medienverbindung beenden, Status online lassen. Keine alten Frames,
  keine falsche Meldung über Control-Verlust, neue Authentifizierung vor Wiedergabe.
- F7 Video- und Audioausfall einzeln im isolierten Fehlertest simulieren.
  R20 fordert Weiterbetrieb des gesunden Pfads und DEGRADED-Alarm erst nach
  1 s Dauer. Das gekoppelte Laborprofil erfüllt diesen Nachweis noch nicht.
  Keine Hardware im laufenden Betrieb abziehen.
- F8 Zweiten Empfänger und Widerruf separat prüfen. Im Einzelempfängerlabor
  zweite Verbindung ablehnen. R21 mit zwei unabhängigen berechtigten
  Empfängern bleibt ein eigener offener Abnahmepunkt.

## 6. L – Ressourcen und Dauerlauf

Terminal 3. Vor dem Start ausreichend freien Platz prüfen. Die Ausgabe
enthält Prozesswerte und keine Mediendaten.

```bash
cd ~/child-client
umask 077
sudo python3 scripts/i45_sample.py --minutes 120 --interval 30 > "$HOME/babycam-I45-resources.csv"
```

L1 15 min Ruhe, L2 30 min regelmäßige Fenster mit vollständigem Nachlauf,
L3 15 min wiederholte Auslösung mit verlängerten Fenstern, L4 60 min
gemischter Betrieb inklusive F5. Danach gesondert 8 h mit --minutes 480
und anderem Dateinamen prüfen. Nur beaufsichtigt. PSS/RSS, Swap, Temperatur,
CPU, PID und Neustarts je Phase auswerten. CPU 100 % entspricht einem Kern,
Temperatur in Milligrad Celsius. Leere Messfelder sind unbekannt. Für jeden
Dienst Median, Spitze und Trend der letzten gegenüber den ersten zehn
Ruheminuten prüfen. Unerwartete Neustarts, monotones Wachstum, thermische
Drosselung, verlorene Ereignisse und ungeklärte Abbrüche untersuchen.
Akkulaufzeit nur mit realer Strommessung separat bewerten.

## 7. Rückbau und Ergebnisse

Vorschau und Android-Überwachung beenden. Im Notfall zuerst Media stoppen.
Die Freigabe bleibt im laufenden System bis zum Rückbau oder Neustart konfiguriert.

```bash
cd ~/child-client
sudo systemctl stop babycam-media.service
sudo bash scripts/i45_mode.sh locked
sudo systemctl show babycam-media -p RestrictAddressFamilies -p ActiveState
sudo systemctl show babycam-{core,media,control@babycam}.service \
  -p Id -p ActiveState -p NRestarts -p MainPID > "$HOME/babycam-I45-status.log"
```

A1 wiederholen, keine Netzwerkfreigabe. Terminal 1 mit Strg+C beenden.
Unter ~/babycam-I45-notizen.txt die Beobachtungen zu Android eintragen.
Nur abgeschlossene, geprüfte Protokolle archivieren:

```bash
cd ~
umask 077
tar -czf babycam-I45-results.tar.gz babycam-I45.log babycam-I45-status.log \
  babycam-I45-resources.csv babycam-I45-notizen.txt
```

Die Gerätestufe bleibt offen, bis die Pflichtfälle mit Belegen ausgewertet sind.
Blockierte oder fehlende Prüfungen nicht als bestanden markieren.
