# Kinderclient – Laborprotokoll 01.12.2026

Status: vom Nutzer auf Zielhardware ausgeführte Teiltests; anhand der übermittelten Konsolenausgaben ausgewertet. Keine Produktfreigabe. Software 0.2.1.dev0; exakter Checkout-SHA des getesteten Geräts nicht erfasst. Hardware Pi Zero 2 W Rev 1.0, IMX219. Debian 13.8 arm64 (Trixie), Kernel zunächst 6.18.60+rpt-rpi-v8, nach Update 6.18.65+rpt-rpi-v8; Python 3.13.5, Picamera2 0.3.39, libcamera 0.8.0+rpt20261104, GStreamer 1.26.2.

## Grundinstallation (T21 Kinderclient, D11/D12/O13)

Imager, WLAN/SSH, Architekturprüfung, Paketinstallation, CLI-Versionen und SSH nach Neustart erfolgreich. Wiederholte Skriptausführung laut Nutzer fehlerfrei. 304 neue Pakete, 194 MB Download, 703 MB zusätzlicher APT-Platzbedarf. Konfigurations-Prüfsumme vorher/nachher und expliziter Negativtest des Installers nicht vorgelegt. T21 teilweise bestanden.

| Messwert | Vor Installation | Nach Installation und Kernelupdate |
|---|---:|---:|
| Linux-RAM | 415 MiB | 415 MiB |
| MemAvailable | 278 MiB | 277 MiB |
| Swap belegt | 0 | 0 |
| Dateisystem belegt | 2,3 GiB | 3,4 GiB |
| Temperatur | 38,6 °C | 45,1 °C |
| Throttling | 0x0 | 0x0 |
| Laufende Dienste | 13 | 13 |

Einzelmessungen unter nicht standardisierten Start-/Umgebungsbedingungen. GPU-Zuweisung 64 MiB, ARM 448 MiB; zram aktiv.

## Kamera und nativer Encoder (O03; Teiltest T01/T22)

IMX219 via rpicam-hello und Picamera2 erkannt; 10 s ohne Vorschau erfolgreich. VC4-Pipeline; 1920×1080-Sensormodus maximal 47,57 FPS laut Treiber, Crop (680,692)/1920×1080. Nativer rpicam-vid-Test: 30 s, 1920×1080, 25 FPS, H.264, 3 Mbit/s, Baseline, IDR-Intervall 25, inline SPS/PPS angefordert; Ausgabe /dev/null, nur PTS gespeichert. /dev/video11 bcm2835-codec-encode im laufenden Prozess geöffnet.

742 Frames, Zeitspanne 29,640205 s, 24,99983 FPS, mittleres Intervall 40,00028 ms, Median 40,00000 ms, Min 39,96000 ms, Max 40,04600 ms, Stichproben-Standardabweichung 0,00351 ms; 0 Intervalle >60 ms, 0 >100 ms. Keine erkennbaren Frame-Aussetzer im erfassten Zeitraum. Profil und Bitrate nicht am Bitstream verifiziert. Native Teilprüfung bestanden; T01 insgesamt offen (Audio und Empfänger fehlen).

## Picamera2-Dualstream (O03; Teiltest T01/T22)

Labor-Skript test_camera.py (Chat-Entwurf, nicht versioniert): Main 1920×1080 YUV420 Rec709, Lores 320×180 YUV420, zusätzlich RAW 1920×1080 SBGGR10_CSI2P, vier Puffer, FrameDurationLimits 40000/40000 µs. Y-Kanal-Differenzanalyse 10 Hz; H264Encoder bitrate=3000000, repeat=True, iperiod=25, Ausgabe /dev/null, PTS separat. Kein explizites Profil im Python-Test. Ein Start/Stopp-Zyklus des Encoders bei weiterlaufender Kamera.

| Messwert | Monitoring vorher 15 s | Encoding 30 s | Monitoring nachher 15 s |
|---|---:|---:|---:|
| Analyse Hz | 10,00 | 10,00 | 10,00 |
| Prozess-CPU (% eines Kerns) | 26,88 | 46,13 | 27,97 |
| MemAvailable min MiB | 213,8 | 207,4 | 217,1 |
| MemAvailable Ø MiB | 215,4 | 209,3 | 224,2 |
| Swap max MiB | 0 | 0 | 0 |
| Temperatur max °C | 41,3 | 45,1 | 44,5 |

Throttling 0x0. Skript erfolgreich beendet. Analysefrequenz und Encoderumschaltung im Kurztest bestätigt; keine Aussage über lückenlose Übergänge oder wiederholte Umschaltung. PTS-Auswertung siehe unten. Keine Aufnahme gespeichert. T22 teilweise bestanden: 207,4 MiB minimale beobachtete Reserve, 127,4 MiB oberhalb vorläufiger 80-MiB-Grenze. Keine PSS-, Gesamt-CPU-, Leistungsaufnahme-, Audio-, WebRTC-, TURN- oder Langzeitmessung. Motion-Werte sind Lastsimulation, kein Nachweis zuverlässiger Erkennung. Nächster Schritt: wiederholte Encoderzyklen und Kameramodul entwickeln. I²S, USV und IR bleiben unvalidiert.

Hinweis: T21/T22 sind hier die Kinderclient-Tests, nicht die gleichnamigen Android-Tests. Die kollidierenden Test- und Entscheidungsnummern sind projektweit zu bereinigen, bevor weitere IDs vergeben werden.

## Ergänzung: PTS-Auswertung Picamera2

750 Frames, 749 Intervalle, 29,959 s Zeitspanne, 25,00074 FPS; Mittel 39,99882 ms, Median 39,99900 ms, Minimum 39,98700 ms, Maximum 40,00700 ms, Stichproben-Standardabweichung 0,00263 ms; keine Intervalle >60 ms oder >100 ms. Kurztest Full-HD-Encoding bei paralleler 10-Hz-Analyse bestanden; keine erkennbaren Frame-Aussetzer. PTS sind keine Messung der Netzwerklatenz. T01/T22 insgesamt weiterhin offen.
