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

## D10b.2 – parallele Zeitdiagnose (implementiert, Zielhardware bestanden)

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


13.12.2026 – D10b.2 parallele Gerätezeitdiagnose bestanden (babycam-D10b-timing.log, Shell-Exit 0 laut Nutzer; Merge PR #68 / 9fb666c50b07, Python CI #983 und License/SBOM #77 erfolgreich). Video: 747 AUs, 30 IDR, 25,005 fps, 9.336.140 Byte, max. AU 60.034 Byte, max. PTS-/Empfangslücke 40,009/45,139315 ms. SensorTimestamp minus Encoder-PTS konstant 2571682363000 ns; BOOTTIME-MONOTONIC-Intervallgrenzen über Lauf -3229 bis 49323 ns, maximale Klammerbreite 51771 ns (Uhrenumrechnung, keine Sensorlatenzgrenze). Sensor bis kodierter Consumer 60,027436–69,284087 ms. Audio: 1500 PCM-Blöcke/1499 Opus-Pakete, 50,011/s, 113101 Byte, kein Clipping, max. PTS-/Empfangslücke 20/82,389962 ms; ALSA avail 40–1370 Frames, Status bis Read 0,094635–1,549578 ms. Residuen gegen nominalen Sampleindex -154431 bis +26728 ns (Spannweite 181159 ns), Endresiduum -120171 ns; kein Nachweis physischer Drift/ADC-Genauigkeit. Erstes Opus-Paket PTS 0, Metadaten-Dauer 13,5 ms, danach 20 ms; PCM nominal 30 s, Summe gemeldeter Opus-Dauern 29,9735 s. Ursache/Clipping/Codec-Lookahead und RTP-Zeitabbildung separat prüfen, keine 6,5-ms-Korrektur allein aus Befund ableiten. Geschätzter Audio-Beginn 244,08634 ms vor Video; Überlappung 29,735793489 s. Beide Cleanups bestätigt. Prozess 32,866932279 s Wandzeit, 23,038266398 s CPU-Zeit, 70,1 % eines Kerns, Peak-RSS 73484 KiB (71,76 MiB); nicht gesamte Systemlast, keine thermische/Langzeitmessung. Keine AV-Sync-/Produktabnahme, keine echten Netzmedien. D10b.2 Diagnose bestanden; gemeinsamer Zeitstempelvertrag vorgeschlagen, Umsetzung/Validierung offen.

## D10b.2 – vorgeschlagener Zeitstempelvertrag nach Gerätebefund

Status: Entwurf für D10b.3/D10b.4, nicht implementiert oder als Produkt-AV-Sync abgenommen.

- Interne Erfassungszeit in ns relativ zu Linux CLOCK_MONOTONIC. Jedes kodierte Objekt bindet Medienart, Quell- und Encodergeneration, Sitzungsfreigabe, Sequenz, ursprünglichen Codec-PTS, Dauer (bei Audio zunächst gemeldete Dauer), Erfassungszeit bzw. Schätzung und Herkunft/Qualität. Herkunft und Unsicherheit nicht durch scheinbar exakte Zahl ersetzen. Empfangszeit gesondert für Frische und Rückstau. Keine Medien in Logs oder IPC.
- Video: SensorTimestamp des tatsächlichen Encoderrequests mittels BOOTTIME/MONOTONIC-Klammer abbilden; Codec-PTS beibehalten, Relation und Generation prüfen. Klammerbreite beschreibt nur Uhrenabbildung; Sensor-/Belichtungslatenz separat. Bei Clock-Domain-/Generationswechsel oder ungültiger Zuordnung aktuelle Ausgabe sperren.
- Audio: ALSA-MONOTONIC-Ringpositionsschätzung und Sampleindex als Kandidat, nicht ADC-Zeit. PCM-Sampleposition/Encoder-Origin nachvollziehbar binden, Residuen und Pufferlatenz messen. Opus-Codec-Lookahead, Start-/End-Clipping, nominelle Paketdauer vs. Buffer-Dauer und RTP-Zeitbasis vor endgültiger Paket-Zuordnung prüfen. Keine automatische Driftkorrektur aus Einzelmessung, keine Verschiebung um 6,5 ms ohne Bestätigung.
- Gemeinsamer sitzungsgebundener Ursprung für beide Pfade; unterschiedliche Startzeiten erhalten, keine unabhängigen Nullsetzungen oder Gleichsetzung von Ankunfts- und Erfassungszeit. Nur nach Freigabe erfasste und zur aktuellen Generation gehörende Nutzdaten verwenden; bei nicht abbildbaren/negativen/regressiven Zeitstempeln Ausgabe sperren statt still klemmen. Umrechnung in Gst-Running-Time/RTP und Start-/Stoppsynchronisation in D10b.4 prüfen.
- D10b.3 kann lokale, begrenzte, widerrufbare Übergabe mit Herkunfts-/Qualitätsmetadaten und getrennten Consumer-Queues vorbereiten. Keine reale Netzfreigabe, kein Vertrauen in eine noch unkalibrierte Audiozeitbasis. D10b.4: lokal dekodierter Rundlauf, Opus-Priming/Clipping, A/V-Zuordnung mit gemeinsamem optisch-akustischem Testereignis, Wiederholungen und längere Laufzeit. Quantitative Produkt-Grenzwerte erst anhand validierter Messungen festlegen.


## D10b.3 – lokale, begrenzte Medienübergabe (implementiert, gesunder Gerätetest und CI bestanden)

LocalEncodedHandoff ist ein einmaliger, expliziter Laborvertrag innerhalb desselben Prozesses. Session-ID, IPC-Epoch-Platzhalter und ComponentGeneration (Quelle/Encoder) je Pfad; keine Verbindung mit IPC-v5 oder einem authentifizierten Peer in dieser Phase. Nur vertrauenswürdige lokale Besitzer dürfen eine Instanz anlegen oder widerrufen. Kein Netzwerk-/Produktfreigabeobjekt, keine Lease-Verlängerung, kein Wiederöffnen einer geschlossenen Instanz. Der isolierte Gerätetest verwendet Epoch/Generationen 1 und eine Laufzeit-Lease von Messdauer + 20 s (maximal 90 s). Kein automatischer Start.

Unveränderliche kodierte Nutzdaten, Sequenz, Codec-PTS, Dauer, geschätzte Erfassungszeit, Empfangszeit, Herkunft. Video: Sensor-Uhrenintervall, nominelle 40-ms-Dauer; Audio: ALSA-/Opus-Zeitkandidat, keine validierte ADC-/Opus-Zuordnung, keine künstliche Unsicherheitsgrenze. Ein gemeinsamer Sitzungsursprung; keine getrennten Nullpunkte. Audio-PTS-Kandidat nur im lokalen Test; nicht als RTP-Zeitvertrag übernehmen. Erfassung vor Freigabe wird verworfen (Audio auf Basis der noch unkalibrierten Schätzung). Nach Beginn führen ungültige Sequenz/Zeit, Überlauf oder fehlende Frische zur verriegelten Schließung des betroffenen Pfads; keine beschädigte GOP fortsetzen. Erste Ausgabe nur mit strukturell passendem SPS/PPS/IDR. Kein vollständiger H.264-Decoder oder parameter-set-ID-Abgleich.

Video: höchstens 8 AUs / 4 MiB; Audio: höchstens 16 Pakete / 64 KiB. Einzelobjektgrenzen 2 MiB / 4096 Byte. Frischegrenze 500 ms für beobachteten Quellfortschritt und Queue-Alter, nur Laborgrenze; keine Produktalarm-Schwelle. Kurzes Schloss ohne externe Callbacks und ohne Warten auf freien Queueplatz. Die Strukturprüfung erfolgt außerhalb des Schlosses; vor Einreihung erneut prüfen. Getrennte Pfade; ein Pfadüberlauf löscht nicht die andere Queue. Lease-Ablauf, Uhrregression oder Sitzungswiderruf sperren beide. Expliziter Pfadwiderruf löscht nur diesen Pfad. Claim enthält ausschließlich Token/Sequenz, kein Payload; atomarer lokaler Commit prüft Lease, Frische, Claim-Identität und Widerruf und verbraucht Bytes genau einmal. Kein Payload verlässt die zählende lokale Senke. Python-RAM-Verwerfen ist keine garantierte physische Nullung. Ablauf wird bei Zugriff geprüft, expliziter Widerruf leert sofort; kein asynchroner Lease-Timer. Künftige appsrc-Ausgabebarriere, authentifizierte Peer-Zulassung, IPC-Lease-/Health-Anbindung und mehrere Empfänger ausdrücklich nicht implementiert.

### Gerätetest

Nach erfolgreichen CI-Prüfungen und Merge von PR #69 child-client synchronisieren; vorhandene Dienste kontrolliert stoppen; beaufsichtigtes Labor ohne Kind. Bestehende Audio-Gerätekennung/Puffergröße verwenden. Aus child-client:

```bash
set -o pipefail
PYTHONPATH="$PWD/src" timeout --kill-after=5s 90s /opt/babycam/venv/bin/python -m babycam.media.d10b_timing --audio-device hw:CARD=adau7002,DEV=0 --channel 0 --buffer-ms 80 --seconds 30 --confirm-local-capture --local-handoff 2>&1 | tee "$HOME/babycam-D10b-handoff.log"
echo "Exit-Code: $?"
```

Zwei Quellen wie D10b.2; zusätzlich zwei getrennte lokale Consumer-Threads. Der normale Test ohne --local-handoff bleibt möglich. Bei Fehler wird die Laborfreigabe widerrufen; nach erfolgreichem Drain ebenfalls. Erwartet: Quellenzählwerte und Bytezahlen stimmen exakt mit lokalen Consumer-Zählern überein; offered=consumed, queued=queued_bytes=0, closed=true, fault=null je Pfad, beide native Cleanups bestätigt, Exit 0. Kein Netzverkehr, keine Aufzeichnung oder Wiedergabe. Die echte Hardware prüft den gesunden Datenpfad; Unit-Tests mit künstlichen Bytes und kontrollierter Uhr prüfen Widerruf zwischen Claim und Commit, alte Token, Ablauf, Rückstau, Frische, IDR-Grenze, Sequenz und Isolation der Pfade. CI und Geräteprüfung offen. D10b.4 muss die tatsächliche Ausgabebarriere, RTP-/Opus-Zeitzuordnung und lokalen Decoder-Rundlauf ergänzen; keine echte Netzfreigabe.


13.12.2026 – D10b.3 lokale Geräteübergabe bestanden (babycam-D10b-handoff.log; Shell-Exit 0 laut Nutzer; Merge PR #69 / 7fa3bec7c484, Python CI #991 und License/SBOM #81 erfolgreich). Alle 12 vorgesehenen Abnahmekriterien erfüllt. Video: 747 AUs, 30 IDR, 25,006 fps, angebotene und verbrauchte 747/747 Objekte bzw. 9.339.323/9.339.323 Byte. Audio: 1499 PCM-Blöcke, 1498 Opus-Pakete, 50,011/s, 1498/1498 bzw. 84.700/84.700 Byte, kein Clipping. Beide Queues am Ende leer, closed=true, fault=null, beide native Cleanups bestätigt; keine vor Freigabe oder vor IDR verworfenen Daten. Gesunder lokaler Drain ohne festgestellte Objekt-/Byteverluste, kein Decoder-/RTP-Nachweis. Peak Video 1/8 AUs, 59.841/4.194.304 Byte (1,43 % Bytebudget); Audio 3/16 Pakete, 180/65.536 Byte (0,27 % Bytebudget). Grenzen unverändert; schneller zählender Consumer nicht repräsentativ für appsrc-/WebRTC-Rückstau. Geschätzte Überlappung 29,715561329 s; Audio-Beginn geschätzt 244,123303 ms vor Video; Kamera-Sensor-minus-PTS konstant 3506566759000 ns, maximale Uhrenklammer 55989 ns, Sensor-zu-Consumer 59,550371–67,282156 ms; Audio-Samplezeitresiduen -316064 bis +10904 ns, maximale Empfangslücke 41,236728 ms. Erster Opus-Buffer erneut 13,5 ms gemeldete Dauer, folgende 20 ms; keine automatische 6,5-ms-Korrektur. Prozess-Wandzeit 32,771831301 s, CPU-Zeit 26,870060952 s (82,0 % eines Kerns), Peak-RSS 74324 KiB (72,58 MiB); im Vergleich zum einzelnen D10b.2-Lauf +11,9 Prozentpunkte eines Kerns, +840 KiB RSS, keine isolierte Overheadmessung oder Langzeitabnahme. D10b.3 gesunder Laborpfad und CI bestanden; Negativtests auf Zielhardware, echte IPC-/Peer-Autorisierung, appsrc-Ausgabebarriere, Opus-/AV-Zeitkalibrierung, WSS-Timing-Risiko und Netzfreigabe offen. Nächster Schritt D10b.4: lokal begrenzter appsrc-/RTP-/WebRTC-Decoder-Rundlauf, zunächst ohne reale Netzfreigabe, Fristen/Cleanup/Widerruf und Medienzeitstempel gesondert absichern. Keine Produktfreigabe.


## D10b.4a – lokaler RTP-Decoder-Rundlauf (implementiert, CI/Pi offen)

D10b.4 wird in lokale RTP-/Decoderprüfung (4a) und separaten abgesicherten lokalen WebRTC-Rundlauf (4b) unterteilt. 4a hat keine Netzwerkkomponenten: appsrc → H.264-Parser / Opus → RTP-Payloader → RTP-Depayloader → Decoder → fakesink. Keine Aufnahme auf Platte, kein Display, kein Audio-Playback, kein Re-Encoding, kein webrtcbin/ICE/DTLS. Bestehende D10a/A3c-Transportpfade unverändert. OpenH264-Softwaredecoder ausschließlich als lokale Prüfsenke, keine Produktwahl für Pi.

Expliziter --local-rtp-Modus des bekannten Paralleltests, je Pfad ein Besitzerthread und eigene Pipeline. Feste Caps, tatsächliche D9-Auflösung 1640×1232, Opus mono 48 kHz. Appsrc block=false ohne leaky-Modus; einziger Producer je appsrc, vor Push Prüfung Anzahl/Bytebestand plus neuer Puffer (Video 4/4 MiB, Audio 8/32 KiB). Bei Rückstau Fehler statt Blockieren oder Verlust. Zusätzliche native Codec-/Parserpuffer nicht durch appsrc-Grenzen bilanziert. PTS/DTS aus gemeinsamer Sitzungszeit, gemeldete Dauer unverändert, kein künstlicher 6,5-ms-Offset. Audiozeit weiterhin unkalibrierter Kandidat. RTP-Headerdiagnose (nur 12 Byte, keine Ausgabe der Header selbst), Sequenzmodulo, Timestamp-Deltas inkl. erster Opus-Pakete, Video-Fragmente mit gleichem Timestamp erlaubt. Kein physischer AV-Sync-Nachweis. Decoder zählt Video-Frames und S16LE-Monosamples; keine Bild-/Toninhalte ausgeben. Video-Zählvergleich exakt; Audio-RTP-Paketzahl exakt, PCM-Abweichung bis 1920 Samples nur Labor-Toleranz für Start/Ende, kein exakter Nachweis der Opus-Clipping-Behandlung.

Dispatch validiert Claim und Freigabe atomar, übergibt dann nur an vertrauenswürdigen lokalen Decoder. Nativer Push außerhalb Queue-Schloss, pro Pfad Dispatch-Schloss; expliziter Widerruf sperrt neue Zulassungen sofort, wartet bereits zugelassenen Push ab. Bereits zugelassene native Daten nicht rückholbar; kein sicherer Netz-Ausgabegate. Fehler → Sperre, kein EOS-Flush, NULL-Cleanup; reguläres Ende → Drain/EOS und bestätigtes NULL. Äußerer timeout begrenzt native Blockaden, keine Cleanup-Garantie bei SIGKILL. Echte IPC-/Peer-Autorisierung und Sperrbarriere im Netzwerkpfad bleiben offen.

Nach Merge von PR #70 child-client synchronisieren, Dienste kontrolliert stoppen; beaufsichtigtes Labor ohne Kind. Bestehendes ALSA-Gerät/Puffergröße verwenden. Aus child-client zuerst kurzer 10-s-Lauf, da Softwaredecodierung zusätzlicher Lastfaktor auf dem Pi Zero 2 W ist:

```bash
set -o pipefail
PYTHONPATH="$PWD/src" timeout --kill-after=5s 90s /opt/babycam/venv/bin/python -m babycam.media.d10b_timing --audio-device hw:CARD=adau7002,DEV=0 --channel 0 --buffer-ms 80 --seconds 10 --confirm-local-capture --local-rtp 2>&1 | tee "$HOME/babycam-D10b-rtp.log"
echo "Exit-Code: $?"
```

Erwartet ca. 250 Video-AUs/Frames, ca. 500 Opus-Pakete, ca. 480000 decodierte PCM-Samples, identische Quell-/Übergabe-/Push-Zähler, beide EOS und NULL-Cleanup bestätigt, Exit 0. Bei Fehler keine Puffer-/Zeitgrenzen blind erhöhen, keine alternative Decoderwahl ohne Auswertung. Log enthält RTP-Deltas, keine Nutzdaten, Input-/Decoder-PTS und Prozessressourcen. AV-Sync und WebRTC-Interoperabilität mit realen Medien weiterhin offen. 4b erst nach erfolgreicher 4a-Prüfung mit isoliertem lokalen Netzpfad und unabhängiger Ausgabefreigabe.

Referenzen: https://gstreamer.freedesktop.org/documentation/app/appsrc.html ; https://gstreamer.freedesktop.org/documentation/rtp/rtpopuspay.html ; https://gstreamer.freedesktop.org/documentation/audio/gstaudiometa.html .


13.12.2026 – D10b.4a erster 10-s-Gerätetest fehlgeschlagen: babycam-D10b-rtp.log, Exit 1, IMX219 konfiguriert, beide Produzenten melden handoff_closed. Primärfehler nicht im Log: run_parallel meldete Produzenten-Folgefehler, close(success=False) ließ Consumer-Fehler unberücksichtigt; Cleanup konnte ursprünglichen Fehler überschreiben. Ursache des ursprünglichen RTP-/Decoderfehlers nicht nachgewiesen. Korrektur: frühe kontrollierte Consumer-Fehlerausgabe vor Widerruf, getrennte Phasen-/Cleanupfehler, zusammengeführte Fehlerdiagnose mit Teilzählern und begrenztem Bus-/appsrc-Kontext, Regressionstests. Keine Lockerung von Puffer-, Zeit-, IDR- oder Sicherheitsgrenzen; keine Netzmedien. CI und Wiederholung desselben 10-s-Aufrufs offen. D10b.4b zurückgestellt bis zur erfolgreichen lokalen Decoderprüfung.


13.12.2026 – D10b.4a Wiederholung r2 nach Diagnosekorrektur (PR #71): Exit 1, Primärfehler video/dispatch/local_appsrc_full. 4/4 AUs und 34754 Byte im appsrc, Eingang 15516 Byte; 9 erfolgreiche Pushes, 4 decodierte Bilder, 37 RTP-Pakete; Audio 32 Pushes/Pakete/Buffers und 30720 PCM-Samples. Beide NULL-Cleanups bestätigt; kein EOS, kein festgestellter RTP-Prüffehler. Softwaredecoder bzw. dessen Pipeline ist wahrscheinlicher Engpass, dauerhafte Überlast vs. Anlaufverzögerung nicht nachgewiesen. Kein Rückschluss auf Produktions-Senderleistung (kein lokaler Videodecoder nötig). Audio-RTP-Deltas 648, danach 960 Ticks; Decoder liefert 960 Samples/Paket im Teillauf. Opus-Priming/Clipping und RTP-Zuordnung bleiben offen. Neuer expliziter Laborparameter --video-decoder v4l2h264dec; Standard openh264dec unverändert, keine automatische Ausweichwahl. Plugin vor Aufnahme prüfen; unveränderte Auflösung 1640×1232/25 FPS, Queue-/Byte-/Frischegrenzen und Decoder-Zählprüfungen. Pi Zero 2 W laut Hersteller H.264 encode/decode 1080p30; gleichzeitiger Betrieb und konkrete D9-Geometrie nicht garantiert. CI und Hardwaretest offen. Bei fehlendem Plugin oder erneutem Rückstau nicht blind Grenzen erhöhen, ggf. getrennten leistungsfähigeren Empfänger für Decoderprüfung konzipieren. Keine Netzfreigabe.

Vor Wiederholung als normaler Benutzer: gst-inspect-1.0 v4l2h264dec. Falls nicht verfügbar, Diagnoseausgabe melden, keine Treiber-/Berechtigungsänderung auf Verdacht. Bei verfügbarem Plugin den bisherigen 10-s-Aufruf mit --video-decoder v4l2h264dec und neuem Log babycam-D10b-rtp-r3.log starten. Keine Änderung des normalen Produktpfads. Referenz: https://www.raspberrypi.com/products/raspberry-pi-zero-2-w/
