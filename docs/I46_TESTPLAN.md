# I4.5.7 und I4.6 – Medienpfad und Abnahme im Labor

## I4.6.9 – Wiederholung mit Android 0.2.5 (37)

Stand 22.12.2026. Nur beaufsichtigt ohne Kind. Pi und App gemeinsam
aktualisieren, die native Bibliothek mit local_services.sh update neu bauen.
Die unten genannten 0.2.4-Messwerte dienen als Vergleich. Vor E4 die
Sperrtests aus A, den ersten Opus-Start und zehn Zyklen in B wiederholen.
C2.1 und C2.2 auf pcm_queue_overflow und RUNTIME_NATIVE_CLOSED prüfen.
Anschließend auf standby wechseln wie unten beschrieben.

1. Zehn Minuten Bereitschaft ohne neue Nutzpakete. Danach für 90 Sekunden
   bewegen, mit 2 bis 10 Sekunden Pause. Ein run, ein positives window,
   keine Schwarzbilder, keine Encoderneustarts. Letzten Reiz markieren.
2. Im Nachlauf nach 20 Sekunden ein Geräusch auslösen. Dasselbe Fenster
   muss bis zum Ablauf des Nachlaufs nach dem letzten erkannten Reiz offen
   bleiben. Danach window=0, Bild verdeckt und Ton stumm.
3. Während HOLD getrennt Kontrolle verlieren und Berechtigung entziehen.
   Keine Verlängerung durch den Nachlauf. Auf i46 revoke und i46_alarm
   achten. Ein neues Fenster braucht eine neue Bestätigung.
4. In 20 unabhängigen Zyklen request_idr, verified_idr after_ms,
   first_submit, decoded_ms, render_ms und erste Audiofreigabe erfassen.
   request_idr=True allein beweist kein IDR. Ausfälle extra zählen.
   Vom Reiz bis zum sichtbaren Bild und hörbaren Ton extern messen.
5. In opus_diagnostics native_feed, pcm_peak_blocks, push_gap_max_ms
   und Fehler prüfen. Kein pcm_queue_overflow oder opus_appsrc_full.
   Last und Temperatur in Ruhe und bei Übertragung mit gleichem Aufbau
   vergleichen. Danach wie unten zurückbauen.

Softwaretest im Checkout mit Testabhängigkeiten ausführbar.

```bash
cd child-client
python3 -m pytest tests/test_i469.py tests/test_standby.py tests/test_i45.py
build=$(mktemp -d)
bash scripts/build_native.sh "$build" ON
PYTHONPATH=src python3 scripts/test_native_audio.py "$build/libbabycam_gate.so"
```

Stand 21.12.2026 · Android 0.2.4 (36) · Geräteprüfung offen.
Nur beaufsichtigte Versuche ohne Kind und ohne private Inhalte. Keine
Aufzeichnung von Bild oder Ton. Der dedizierte Elternclient bleibt unverändert.

## Verarbeitung auf dem Kinderclient

| Bereich | Python vor I4.5.7 | Native Arbeit und Änderungen |
|---|---|---|
| Kamera | Picamera2 konfigurieren, Aufträge, Zeitstempel, Bilder zur Analyse auswählen | libcamera, ISP, Kameratreiber |
| Analyse | Bewegung und Geräusch auswerten, Fenster, Schwellwerte, Entprellung, Ereignisse und Nachlauf | NumPy-Rechenkerne, native PCM-Bereitstellung |
| H.264 | Encoder starten und stoppen, Output-Callback je Access Unit, Schlüsselbild- und NAL-Prüfung, SPS/PPS und Profil, Zeitbasis | Hardwareencoder. I4.5.7 trennt Abmeldung beim Kameraeigentümer und blockierenden Abbau. Neustart erst nach bestätigtem Stopp |
| Audio | Quelle und Worker steuern, Blöcke zuordnen, Zeitstempel und Dauer, Opus-Pakete validieren | ALSA, PCM-Ring, Konvertierung, Opus und native Übergabe. Kurze begrenzte Wiederholung bei vollem Opus-Eingang |
| Übergabe | Warteschlangen, Token, Alter und Generation, Zeitachse, Kapazitätskontrolle und Fehlerbehandlung | Videokopie in GstBuffer nativ. Begrenztes Warten beim Videoanlauf, keine Verlängerung der Altersgrenzen |
| RTP | Vorher Python-Probes für Fragmentdiagnose | Payloader, Gate und Fragmentmessung in C im I4.5-Ereignispfad. Keine Python-Rückrufe pro RTP-Fragment. Separates D10c-Vergleichsprofil bleibt erhalten |
| Transport | Pipeline, lokale Kandidaten, SDP-Prüfung, Signalisierung, Freigaben, Watchdogs, Fehlerberichte | GStreamer, ICE, DTLS und SRTP. I4.6 verteilt vollständige Einheiten in Python, prüft je Empfänger und Spur in C |

Die Hotspots auf AU-Ebene bleiben messbar. Bei Ressourcenproblemen im
Dauertest zuerst Verteilung, Zeitstempelprüfung und H.264-Analyse profilieren
und gezielt nach C verlagern. Android verwendet Kotlin und natives WebRTC.

## 1. Software und Voraussetzungen

Im Checkout mit Testabhängigkeiten ausführen.

```bash
git rev-parse HEAD
(cd child-client && python3 -m pytest tests/test_standby.py tests/test_i45.py tests/test_event_native.py)
(cd mobile-app/android && gradle --no-daemon :app:testDebugUnitTest :app:lintDebug :app:assembleDebug)
```

Der WebRTC-CI-Test in child-client/scripts/test_native_audio.py verwendet
zwei lokale GStreamer-Peers ohne Medienvorlauf, zwei Freigaben über dieselbe
Verbindung, synthetische kleine H.264-Bilder mit dem vereinbarten SPS-Profil
und Opus. Zusätzlich werden gesperrte Daten direkt in beide appsrc eingespeist.
Er prüft RTP, keine Dekodierung auf Android, keine Pi-Kamera und keine komplette
Steuerung. Die bisherigen Gerätemessungen gehören zum älteren Softwarestand.

Zuerst [I4.5.7](I45_TESTPLAN.md) einschließlich Update der nativen Bibliothek,
A/B/C1–C3 und Rückbau durchführen. Bei Sperrfehler abbrechen. Für I4.6 sind
ein provisioniertes Telefon, direktes WLAN und das tatsächlich vom Encoder
gelieferte Profil 42c028 erforderlich. Bei abweichendem SPS bleibt Video zu.

## 2. Start und Beobachtung

Auf dem Pi als babycam, im ersten Terminal.

```bash
cd ~/child-client
START=$(date --iso-8601=seconds)
read -rp 'WLAN-IPv4 des Telefons: ' PHONE
read -rp 'Provisionierte Client-UUID: ' VIEWER
sudo bash scripts/i45_mode.sh standby "$PHONE" "$VIEWER" --confirm-real-media
sudo journalctl -b --since "$START" -f -o short-monotonic -u babycam-media -u babycam-core -u babycam-control@babycam
```

Android verbinden, Ereignisvorschau aktivieren und „I4.6 · Bereitschaft“
wählen. Die App im Vordergrund lassen. Für jeden Versuch Uhrzeit, Version,
run und window festhalten. Keine Identitäten oder privaten Daten teilen.

## 3. Prüffälle

1. Vor Aktivierung und danach je zehn Minuten Ruhe. Erst nach geprüfter
   Verbindung bereit melden. In Ruhe je Empfänger 0 neue Audio- und
   Video-Nutzpakete am Gate und Empfänger. ICE, DTLS und RTCP getrennt
   betrachten. Keine alte Vorschau, kein Ton.
2. Bewegung, Geräusch und beides, zunächst 20, dann 100 Wechsel, je ein
   Ereignis über 60 s und über 10 min. Nach jedem Nachlauf Fenster 0.
   Bei stabiler Verbindung gleicher run und steigende Fenster. Neue
   Testtafel und Tonfolge je Fenster, keine alten Inhalte. IDR mit SPS/PPS
   und Ton unabhängig prüfen. Ergebnisse blockweise exportieren, da Berichte
   begrenzt sind. Mit und ohne erfolgreichen IDR-Aufruf vergleichen.
3. In Ruhe und während eines Ereignisses WLAN unterbrechen, separat
   Steuerung stoppen und wieder starten. Verlust und Sperre prüfen,
   nach Neuaufbau neue Authentifizierung und keine alte Freigabe.
   Falsche Identität, falsche Zuordnung, veraltete Sitzung, fehlende
   Bestätigung und Widerruf müssen gesperrt bleiben. Bei Widerruf muss die
   Verbindung schließen. Niemals bei unbestätigter Verbindung bereit melden.
4. Video und Ton separat im Testaufbau ausfallen lassen. Fehler anzeigen,
   gesunden freigegebenen Pfad weiter prüfen, bei Wiederkehr frische Daten.
   Oberfläche neu erstellen. Home und Sperrbildschirm müssen die Laborfreigabe
   beenden. Im Vordergrund neu aktivieren. Kein Hintergrundbetrieb zugesichert.
5. Mit zweiter eigenständiger Provisionierung den Modus erneut starten.
   Reihenfolge der beiden Listen identisch halten.

```bash
read -rp 'Zweite WLAN-IPv4: ' PHONE2
read -rp 'Zweite Client-UUID: ' VIEWER2
sudo bash scripts/i45_mode.sh standby "$PHONE,$PHONE2" "$VIEWER,$VIEWER2" --confirm-real-media
```

Beitritt während eines Ereignisses, getrennte Abmeldung, Verlust und
Widerruf je Telefon prüfen. Der andere Empfänger muss weiterlaufen.
Bei einem Fehler keine R20/R21-Abnahme.

## 4. Messungen und Rückbau

Je Betriebszustand CPU, RSS/PSS, Temperatur, Neustarts, WLAN-Bytezähler und
externe Energiemessung vergleichen. Für acht Stunden 480 Minuten wählen.
Im zweiten Pi-Terminal vor und nach jedem Lauf WLAN-Zähler lesen.

```bash
cd ~/child-client
cat /sys/class/net/wlan0/statistics/{rx,tx}_bytes
sudo python3 scripts/i45_sample.py --minutes 120 --interval 30 > "$HOME/i46-$(date +%s).csv"
cat /sys/class/net/wlan0/statistics/{rx,tx}_bytes
```

Android mit gleicher Helligkeit und Testdauer messen. Zusätzlich Akkustand,
Temperatur, Prozess-CPU, Speicher und WLAN-Verkehr je Telefon festhalten.
WLAN-Gesamtbytes sind kein Nachweis für Medienfreiheit.

Pi-Zeiten ab Authentifizierung, Offer, Gathering, Answer, ICE und verbundenem
Peer getrennt lesen. Ereignis am Verteiler und Bestätigung in mono_ns,
erste Einlieferung mit capture_age_ms. counters enthält kumulative Pakete,
Marker, verworfene Pakete sowie monotone ns für erstes RTP und ersten Marker
seit Öffnung. Ein Marker allein beweist kein vollständiges Bild.
Android meldet Fenster, Dekodierfortschritt, Renderer und Audiofreigabe.
Zähler werden periodisch gelesen. Keine absoluten Geräteuhren subtrahieren.
Für die gesamte Strecke Ereigniserkennung, sichtbare Anzeige und hörbaren
Ton extern auf gemeinsamer Zeitbasis messen. Ausfälle separat ausweisen.
Vorschläge für warmen Start sind Bildmedian ≤ 300 ms, p95 ≤ 500 ms und
Ton ≤ 300 ms. Kaltstart bis Bild ≤ 2 s. Energie und Latenz bei ständigem
Hardwareencoding in einem getrennten Vergleichsversuch prüfen.

Android-Vorschau beenden, im ersten Terminal Strg+C, dann immer zurückbauen.

```bash
sudo bash scripts/i45_mode.sh locked
sudo journalctl -b --since "$START" -o short-monotonic --no-pager -u babycam-media -u babycam-core > "$HOME/i46-$(date +%s).log"
sudo systemctl show babycam-{core,media,control@babycam}.service -p Id -p ActiveState -p NRestarts
```

Nach Rückbau keine Wiedergabe bei Ereignis. Ergebnisse je Fall als bestanden,
fehlgeschlagen oder offen erfassen. Bei unerwarteter Übertragung sofort sperren.
