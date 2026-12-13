# D10b – reale kodierte Medienquellen

Stand 13.12.2026. A3c Alpha 16: drei Geräte-Regressionstests laut Nutzer bestanden, manueller STOP/DONE mit Sender-Cleanup und Exit 0. WSS-Timing-Risiko getrennt offen. Keine Produktfreigabe.

## D10b.1 – lokale Quellenprüfung (implementiert, native Prüfung bestanden)

- Bestehendes D9-Profil 1640 × 1232, 25 fps, H.264-Hardwareencoder 3 Mbit/s, baseline, repeat SPS/PPS, iperiod=25, geprüfter Picamera2-Detach-Pfad.
- Bestehendes INMP441/ALSA-Format S32LE stereo 48 kHz, ausgewählter Monokanal; Opus 32 kbit/s, 20 ms, kein DTX.
- Explizites GstOpusPipeline.pull_encoded() liefert begrenzte unveränderliche Paketbytes und PacketInfo plus ursprüngliche relative PCM-Zeit. Bestehendes pull() liefert weiterhin nur Metadaten; kein Nutzdatentransfer im IPC-v5-Worker.
- Lokaler CLI-Test liest jeweils eine Quelle im RAM, prüft H.264-Annex-B/NAL-Struktur, initiale und wiederholte IDR mit SPS/PPS, Flag, Größen-/PTS-/Fortschrittsgrenzen bzw. Opus-Caps, Paketgröße, Dauer und PTS. Keine vollständige Bitstream-/Decoderprüfung, kein Hörbarkeitsnachweis. Ausgaben nur Zähler, Größen, Zeitstempel und kontrollierte Diagnosecodes; keine Medienkopie auf Platte. Keine Netzwerkverbindung, keine Serviceaktivierung, keine Änderung von PKI, IPC-v5 oder synthetischem Sender.
- Separate Prüfungen, kein simultaner AV-Lasttest und keine Aussage zu AV-Sync. Vorhandene Queue-/Cleanup-Schutzmechanismen bleiben aktiv. CLI erlaubt ausschließlich expliziten Start, begrenzte Messzeit; äußeres timeout begrenzt native Blockaden, garantiert bei SIGKILL keinen Cleanup.

## Geräteprüfung

Nur beaufsichtigtes Labor ohne Kind, normaler Benutzer. Andere Kamera-/Audio-/Babycam-Prozesse vorher kontrolliert beenden; nicht während einer Überwachung. PC-Checkout nach Merge aktualisieren und nur child-client synchronisieren; vorhandene /opt/babycam/venv, keine Installation oder Konfigurationsänderung erforderlich. Aus child-client:

```bash
set -o pipefail
PYTHONPATH="$PWD/src" timeout --kill-after=5s 45s /opt/babycam/venv/bin/python -m babycam.media.d10b_sources --video --seconds 10 --confirm-local-capture 2>&1 | tee "$HOME/babycam-D10b-video.log"
echo "Exit-Code: $?"

arecord -l
# hw-Gerät und Puffer gemäß bereits geprüfter Konfiguration wählen:
PYTHONPATH="$PWD/src" timeout --kill-after=5s 45s /opt/babycam/venv/bin/python -m babycam.media.d10b_sources --audio-device hw:CARD=adau7002,DEV=0 --channel 0 --buffer-ms 80 --seconds 10 --confirm-local-capture 2>&1 | tee "$HOME/babycam-D10b-audio.log"
echo "Exit-Code: $?"
```

Der Audio-Gerätename und Puffer sind Beispiele aus D8; bei abweichendem zuvor validiertem Aufbau die vorhandenen Werte verwenden. Bei Fehler keine Format-/Treiber-/Versionsschutzregeln umgehen. Keine App-Aktualisierung. Nur bei beiden Exit 0 und bestätigtem Cleanup fortfahren. Erwartet ca. 250 AUs/25 fps, wiederholte IDR; ca. 500 Opus-Pakete/50 pro Sekunde, ggf. Anlaufabweichung. PTS-basierte Rate und beobachtete Empfangsspanne sind unterschiedliche Messgrößen.

## D10b.2 – Zeitbasis (offen)

Picamera2 liefert Encoder-PTS in µs; Ursprung und Bezug zu SensorTimestamp sowie CLOCK_MONOTONIC auf der Zielhardware nachweisen. ALSA-arecord liefert derzeit nur PCM-Sampleindex und Empfangszeit, keinen Hardware-Erfassungszeitstempel. Opus-PTS relativ zum ersten PCM-Block (GStreamer-Encoderverzögerung berücksichtigen). Empfangszeit nicht mit Erfassungszeit gleichsetzen, keine unabhängigen Nullpunkte als AV-Sync verkaufen. Gemeinsame nachgewiesene Zeitbasis, Unsicherheits-/Driftmessung und Pufferlatenz sind Voraussetzung für gekoppelte reale Ausgabe. Falls nötig ALSA-Backend mit Hardware-/Statuszeitstempel separat entwerfen und prüfen.

## D10b.3/D10b.4 – Übergabe und lokaler Transport (offen)

Separater begrenzter Consumer je kodiertem Pfad, keine Blockierung der lokalen Erkennung. Video ausschließlich ab geeigneter SPS/PPS/IDR-Grenze; nach Überlauf/Sequenzfehler nicht mit beschädigter GOP fortsetzen. Epoch/Quellgeneration/Encodergeneration/Lease und getrennte autorisierte Peer-Sitzung, frische Quelle, erneute Prüfung direkt an der Ausgabegrenze, Widerruf leert Queues. Kein Rohmedien-IPC. Zeitbasis und Datenvertrag vor Anbindung von appsrc (video/x-h264 stream-format=byte-stream alignment=au; audio/x-opus); kein Re-Encoding, keine echten Netzmedien ohne zusätzliche Sicherheitsabnahme in D10c. Mehrere Empfänger D10d. Bestehender A3c-Laborsender bleibt synthetisch.

JVM-/Android-Code unverändert. Python-Regressionstests prüfen Struktur, Zeitstempelgrenzen, Metadatenpfad ohne Kopie und explizite Opus-Nutzdatenkopie mit Größenlimit. CI und native Pi-Geräteprüfung offen.


13.12.2026 – D10b.1 Geräteprüfung bestanden: babycam-D10b-video.log: libcamera 0.8.0+rpt20261104, IMX219, Main 1640×1232 YUV420, Lores 320×240, Raw 1640×1232 10 bit; 248 H.264-AUs, 10 IDR, 3.101.096 Byte, 25,005 fps, max. AU 57.298 Byte, max. PTS-Lücke 39,999 ms, max. Empfangslücke 42,865 ms, PTS-Spanne 9,877867 s, Empfangsspanne 9,880828791 s, Cleanup bestätigt. babycam-D10b-audio.log: 500 PCM-Blöcke, 499 Opus-Pakete, 28.518 Byte, 50,033/s, max. Paket 81 Byte, max. PTS-Lücke 20 ms, max. Empfangslücke 20,388066 ms, kein Clipping, PTS-Spanne 9,9535 s, Empfangsspanne 9,919372295 s, Cleanup bestätigt. Beide Logs melden lokale Quellenprüfung bestanden; Beide Shell-Exitcodes 0 durch Nutzer am 13.12.2026 bestätigt. Python CI #975 und License/SBOM #73 des Merge-Commits ff2f503 bestanden. Getrennte lokale Läufe, beide PTS beginnen bei null; keine gemeinsame Erfassungszeitbasis, keine Messung der AV-Synchronität, keine Decodier-/Hörbarkeits-/Lastabnahme oder Netzfreigabe. D10b.2 folgt: Kamera-Sensorzeit und Encoder-PTS pro tatsächlich zugeordnetem Frame untersuchen, ALSA-Zeitstempel-/Sampleposition samt Pufferverzögerung und Clock-Domain prüfen, dann parallele lokale Messung mit Unsicherheits-/Driftdiagnose. Opus-PTS-Ursprung und Anlauf-/Encoderverzögerung gesondert untersuchen; keine Synchronisierung über unabhängige erste Pakete. Keine Änderung an Android, Diensten, PKI oder Sender. WSS-Timing-Risiko getrennt offen. Keine Produktfreigabe.

## D10b.2 – parallele Zeitdiagnose (implementiert, Zielhardware offen)

Der libcamera-0.8.0-Vertrag verwendet CLOCK_BOOTTIME für SensorTimestamp; der Picamera2-V4L2-Pfad leitet laut Upstream den relativen Encoder-PTS daraus ab. Die exakte lokale Picamera2-0.3.39-Implementierung muss auf dem Pi bestätigt werden. Der ausschließlich für diesen Test aktivierte Hook in _timestamp() übernimmt Metadaten desselben Encoderrequests; unveränderte native PTS-Erzeugung, Zuordnung per PTS (maximal 32 offene Einträge), keine FIFO-Annahme. Fehlende/inkonsistente Zuordnung verriegelt die Encoder-Ausgabe. Reguläre VideoEncoder-Aufrufe bleiben unverändert. BOOTTIME/MONOTONIC werden verschachtelt abgetastet; das Intervall begrenzt nur die Uhrenumrechnung, nicht Belichtungs-/Sensorlatenz. Suspend/Offsetänderungen anhand der Statistik prüfen; keine automatische Korrektur für Produktbetrieb.

Neuer separater ALSA-Diagnosepfad via libasound.so.2/ctypes (64-Bit Linux, keine zusätzlichen Python-Pakete): direktes hw-Gerät, exakte 48 kHz/S32_LE stereo, 960 Frames/Periode und 80/160/240-ms-Puffer, MONOTONIC-Timestamp aktiv, snd_pcm_htimestamp nach jedem vollständigen Lesevorgang. Ringpositionsschätzung Blockbeginn = Statuszeit minus (verbleibende Frames + gelesene Frames)/48000. Keine ADC-Hardwarezeit behaupten; Treiber-/DMA-/FIFO-Latenz und Statusaktualisierung bleiben unkalibriert. Kein XRUN-Recovery, kein Formatfallback. Vorhandenes arecord-/IPC-v5-Backend unverändert. Opus-Start-PTS/Dauern, kumulierte Dauer und Samplezeit-Residuen ausgeben; noch keine absolute Opus-Zuordnung oder Driftkorrektur.

Zwei Besitzerthreads, gemeinsame Startbarriere, mindestens Messzeit minus zwei Sekunden geschätzte Überlappung. Separate Fortschritts-/Cleanup-Prüfung, bei Fehler kein Erfolg. Nur aggregierte Zahlen, keine Medien auf Platte oder Netzwerk. Kein Produktbetrieb. Zusätzlich aggregierte Prozess-Wandzeit, CPU-Zeit, CPU-Prozent relativ zu einem Kern und Peak-RSS (Linux KiB) ausgeben; keine vollständige thermische/Langzeit- oder physische AV-Sync-Abnahme. Kein Android-/PKI-/Dienst-Update.

Nach Merge von PR #68 den child-client-Ordner wie gewohnt synchronisieren. Dienste kontrolliert stoppen; beaufsichtigtes Labor ohne Kind. Bestehende Audio-Gerätekennung und Puffergröße verwenden. Aus child-client:

```bash
set -o pipefail
PYTHONPATH="$PWD/src" timeout --kill-after=5s 90s /opt/babycam/venv/bin/python -m babycam.media.d10b_timing --audio-device hw:CARD=adau7002,DEV=0 --channel 0 --buffer-ms 80 --seconds 30 --confirm-local-capture 2>&1 | tee "$HOME/babycam-D10b-timing.log"
echo "Exit-Code: $?"
```

Erwartet ca. 750 AUs/25 fps, 1500 PCM-Blöcke/Opus-Pakete (Anlaufabweichung), gültige Kamera-PTS-Zuordnung, plausible ALSA-Ringpositionen, Überlappung mindestens 28 s und beide Cleanups bestätigt. Exit 0 bedeutet Diagnose erfolgreich, nicht AV-Sync bestanden. Bei Fehler keine Versions-/Formatgrenzen umgehen. Testlog und Exit-Code auswerten, danach Zeitvertrag/Unsicherheitsgrenzen festlegen. D10b.3 bleibt offen.

Referenzen: https://docs.libcamera.org/v0.8.0/public-api/namespacelibcamera_1_1controls.html ; https://github.com/raspberrypi/picamera2/blob/main/picamera2/encoders/encoder.py ; https://github.com/raspberrypi/picamera2/blob/main/picamera2/encoders/v4l2_encoder.py ; https://www.alsa-project.org/alsa-doc/alsa-lib/group___p_c_m.html ; https://docs.kernel.org/next/sound/designs/timestamping.html .
