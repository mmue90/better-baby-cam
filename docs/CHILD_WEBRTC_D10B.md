# D10b – reale kodierte Medienquellen

Stand 13.12.2026. A3c Alpha 16: drei Geräte-Regressionstests laut Nutzer bestanden, manueller STOP/DONE mit Sender-Cleanup und Exit 0. WSS-Timing-Risiko getrennt offen. Keine Produktfreigabe.

## D10b.1 – lokale Quellenprüfung (implementiert, native Prüfung offen)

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
