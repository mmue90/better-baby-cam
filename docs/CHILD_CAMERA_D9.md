# D9 – Kamerabildausschnitt und verbleibende Medienvalidierung

Stand 08.12.2026. R01 geändert: großer unverzerrter Bildausschnitt vor festem Full-HD-Format. D8e.6 teilweise bestanden; lange H.264-Stopps/Statusalterung und sporadischer Opus-Erststartfehler bleiben offen. T18 entfällt.

| Phase | Aufgabe | Status |
|---|---|---|
| D9a | Vollständigen 2×2-Binning-Sensormodus und H.264-Hardwareencoder prüfen | Isolierter Hardwaretest bestanden |
| D9b | Kameraprofile/Auflösung konfigurierbar machen | Entfallen, Nutzerentscheidung; ID reserviert |
| D9c | Gewählte feste Kamerakonfiguration integrieren, Motion/ROI anpassen | Implementiert; CI bestanden, Hardware offen |
| D9d | Lange native H.264-Stopps und Statusalterung untersuchen | Offen |
| D9e | Bildqualität, Ressourcen, Medien- und Zuverlässigkeitsregression | Offen |

## D9a – isolierter Hardwaretest

Separater test_D9a.sh D9a-r1 SHA256 4db9120dae7778a498e236f69d65ed3410a043e2ffe2e151ce81facfccc12411. Auf normalem Babycam-Benutzer, beaufsichtigt ohne Kind; keine anderen Kamera-/Babycam-Prozesse; kein Neustart/Deployment nötig. Python aus /opt/babycam/venv (BABYCAM_PYTHON optional für lokalen Selbsttest), vorhandene Picamera2-Installation, vcgencmd. Keine Netzübertragung, Medienaufzeichnung oder Reizerzeugung. Bestehende Kamera-/Encoderdateien und Konfiguration unverändert. Encoder verwendet installiertes VideoEncoder einschließlich Picamera2-0.3.39-Detach-Versionsschutz, 3 Mbit/s, baseline, iperiod=25, repeat, Queue=8; kein Softwareencoder-Fallback.

| Testfall | Sensor (10 bit) | Main YUV420 | Lores YUV420 | Erwarteter Crop in nativen Sensorpixeln |
|---|---|---|---|---|
| reference | 1920×1080 | 1920×1080 | 320×180 | (680,692,1920,1080) |
| full | 1640×1232 | 1640×1232 | 320×240 | (0,0,3280,2464) |
| fallback | 1640×1232 | 1440×1080 | 320×240 | (0,0,3280,2464) |

Alle 25 fps (40 ms), 4 Puffer; bei full/fallback expliziter ScalerCrop. Modus-/Crop-Referenz: https://www.raspberrypi.com/documentation/accessories/camera-software.html (list-cameras IMX219). Fallback 4:3 mit minimaler Seitenverhältnisabweichung vom Sensor. Pro Fall frischer Prozess, 4 s Warmup, 4 s IDLE, drei Zyklen je standardmäßig 10 s H.264 und 3 s OFF. Aufruf all (Standard), reference, full, fallback, selftest; --seconds 5..30. Prüft tatsächlich konfigurierte Main/Lores/Raw-/Sensorgrößen, ScalerCrop an Frame-Metadaten (max. 8 native Pixel je Rand Abweichung als Diagnose-/Prüftoleranz), Luma-Form und 9–11 Kopien/s, 24–26 fps und Mindestframezahl, monotone PTS, <=120 ms PTS-Lücke, initiales Keyframe, SPS/PPS/IDR, SPS-Baseline und sichtbare Auflösung inkl. Makroblock-Crop. Keine Decodier-/Bildqualitäts- oder Motion-Detektionsabnahme. Native Start-/Stoppzeiten, beobachtete Sensorzeitstempellücken, CPU-Zeit, max. RSS und Thermik je Fall. Luma-Kopien sind nicht die tatsächliche Motion-Analyse; kein Audio/Core/IPC und kein vollständiges AV-Ressourcenprofil. Kein künstlicher Fortschritt.

Sicherheits-/Abbruchvorkehrungen: freie 64 MiB vor Start, keine fremden Prozesse beenden, Temperatur <80 °C und get_throttled=0x0 vor/nach und zwischen Zyklen, begrenzte Prozesszeit; bei unsicherer Bereinigung, Timeout oder Konfigurationsänderung keine weiteren Fälle. Ein fehlgeschlagener bevorzugter Modus kann bei bestätigter Bereinigung vom Fallback-Test gefolgt werden; Runner Exit 1 bei einem fehlgeschlagenen Fall, kein Produktfehler allein daraus ableiten. Kein garantierter Schutz bei Stromausfall oder SIGKILL. Archiv babycam-D9a.*.tar.gz mit observations.json und je Fall camera.log/result.json; keine Rohmedien. Bash-Syntax, Python-Selbsttest (SPS/Crop/NAL) bestanden; SPS-Parser zusätzlich mit synthetischen FFmpeg/libx264-Baseline-Streams aller drei Auflösungen im RAM geprüft (keine FFmpeg-Abhängigkeit auf Pi). Keine native Ausführung oder vollständige Hardware-/CI-Abnahme. D9a vorbereitet, Ergebnis offen. Keine verbindliche neue Bildrate-/Ressourcengrenze aus Runner-Prüfzielen abgeleitet.


## D9a – Hardwareauswertung

Archiv babycam-D9a.84z56upq.tar.gz, D9a-r1 all, Core/Media-Version 0.2.1.dev0, Picamera2 0.3.39, libcamera 0.8.0+rpt20261104, Boot 84579ce5-1687-4ea7-88f4-9e3f052e3022 (derselbe Boot wie D8e.6). Runner und alle drei Fallprozesse Exit 0, passed/cleanup_safe true, kein Restprozess, Konfigurationshash vor/nach unverändert. Zwei installierte Modul-SHA256 dokumentiert, kein vollständiger Git-Abgleich. Neun Zyklen à ca. 10 s H.264. Keine Mediennutzdaten gespeichert.

| Modus | SPS sichtbare / kodierte Größe | H.264 fps (ca.) | Frames | Max. PTS-Lücke (ms) | CPU-Zeit (s) | Max. RSS (MiB) |
|---|---|---:|---:|---:|---:|---:|
| reference | 1920×1080 / 1920×1088 | 25,000 | 753 | 40,005 | 19,907 | 55,383 |
| full | 1640×1232 / 1648×1232 | 25,005 | 753 | 40,000 | 19,809 | 55,652 |
| fallback | 1440×1080 / 1440×1088 | 25,005 | 753 | 40,008 | 17,825 | 55,648 |

Alle neun Zyklen SPS profile_idc 66 (Baseline), constraints 128, level_idc 40, PPS/IDR/initiales Keyframe vorhanden, 11 Keyframes und 251 Frames pro Zyklus, keine Encoderfehler. Luma-Kopien in ACTIVE ca. 10,075/10,077/10,081 Hz. Sensor/Raw/Main/Lores tatsächlich wie angefordert konfiguriert. Je Modus 1182 beobachtete Frames (Warmup/Idle/Active/Off) mit konstantem ScalerCrop: reference (688,700,1920,1080), full/fallback (8,8,3280,2464). PixelArrayArea (0,0,3296,2480), PixelArrayReadableArea/ActiveAreas (8,8,3280,2464); vorab angeforderter Crop (0,0,3280,2464) wurde in diesem Treiber auf die aktive Fläche korrigiert. D9c sollte gemessene native Koordinaten verwenden und erneut prüfen. Mode-Liste auf Zielgerät: 1640×1232 10 bit 81,07 fps, 1920×1080 47,57 fps, 3280×2464 21,19 fps; deklarierte Maxima, nicht getestete Encoder-FPS. 100 % aktive Sensorfläche laut Crop-Metadaten bei full; kein unabhängiger visueller Bildfeld-/Verzerrungsnachweis. Fallback mit minimaler Seitenverhältnisabweichung.

Native Startmittel 46,923/47,721/49,732 ms. Native Stopps reference 414,736/413,631/412,439 ms, full 412,818/412,462/412,511 ms, fallback 412,034/412,163/412,637 ms. Alle neun Stopps lang, OFF-Zeitstempellücken der synchronen Runner-Beobachtung ca. 440 ms. Runner liest während des nativen Stopps keine Frames; kein Nachweis eines tatsächlichen Sensorausfalls. Kein Core oder IPC in D9a; daher keine direkte Aussage über DEGRADED/Frischeverletzungen. Reproduzierbarkeit in diesem Prüfaufbau verbessert, nicht als Modusproblem eingrenzbar; D9d bleibt erforderlich. Throttling 0x0 bei allen Snapshots, höchste dokumentierte Temperatur 40,8 °C. Berechnete vier Main/Lores/Raw-Puffersätze 22,08/21,95/19,31 MiB laut framesize, keine vollständige CMA-/Speicherbilanz. Isolierter Prozess-CPU-/RSS-Vergleich (keine AV-/Core-/Motion-Messung, keine Energie- oder Langzeitmessung).

Bewertung: D9a im vorgesehenen isolierten Umfang bestanden. Feste Zielkonfiguration für D9c: 1640×1232 Main und Sensor (10 bit), 320×240 Lores, 25 fps, vier Puffer, nativer Vollcrop (8,8,3280,2464), bisherige H.264-Parameter unverändert. 1440×1080 nur erfolgreich getestete technische Alternative, kein automatisches Fallback oder auswählbares Profil. D9b bleibt entfallen. D9c–e offen: Integration inklusive Luma-Form, ROI und Auflösungsannahmen, tatsächliche Detektionsqualität/Nachtsicht, AV/IPC/Ressourcen und Empfängerkompatibilität prüfen. D8e.6 bleibt teilweise bestanden; kein Laufzeitcode geändert, kein Merge/Deployment, keine Produkt-/Netzfreigabe.


## D9c – Integration des festen Vollsensormodus

Implementierung: gemeinsame Konstanten in common/video_format.py, Kamera Main/Sensor 1640×1232 (10 bit), Lores 320×240 YUV420, ScalerCrop (8,8,3280,2464), 25 fps und vier Puffer. Gemeinsame copy_luma-Funktion in camera.py für direkte Erfassung, AnalysisWorker, CameraWorker (D8/IPC v5) und Paralleltest: vollständige 240×320-Y-Fläche, uint8, YUV420-Array mit 360 Zeilen und mindestens 320 Spalten; Chroma und Stride-Padding ausgeschlossen, Kopie vor Freigabe. Alte/fehlerhafte Pufferform wird abgelehnt. MotionDetector erwartet 240×320 einschließlich optionaler ROI; bisher keine konfigurierte ROI in YAML, Standard bleibt gesamtes Bild. Keine Änderung der Erkennungsparameter, Analysefrequenz, Encoder-/Audio-/IPC-/Frische-/Lease-/Recovery-Grenzen, H.264-Bitrate oder Pufferanzahl. Keine dynamische Kameraauflösung oder Fallback (D9b entfällt). D9d bleibt offen.

Konfigurationsmigration: config_version 1 und Schema bleiben erhalten; video.width/height der Beispiel-YAML auf 1640/1232 geändert, explizite alte 1920×1080-Werte werden mit Migrationshinweis abgelehnt, andere abweichende Auflösungen ebenfalls. Bestehende Datei sichern und nur diese beiden Werte ändern, insbesondere VOX- und übrige Parameter erhalten. Installer überschreibt vorhandene Datei nicht. Keine automatische Migration, kein Deployment.

Tests: bestehende Kamera-/Motion-/Analyse-/Videokomponenten-Fixtures angepasst, zusätzliche Prüfungen für vollständige Kamerakonfiguration, untere 60 Luma-Zeilen, Kopie ohne Chroma/Stride, ungültige Form/Datentyp, Motion und ROI im neuen Bildbereich, alte Geometrie und Konfigurationsmigration. CI und Zielhardwareausführung noch offen. Hardwareprüfung mit tatsächlichem Core/Media (kurzer natürlicher oder kontrollierter Ereignis-/Ruhetest), ScalerCrop und SPS im isolierten D9a bereits bestätigt; reale Detektionsqualität/Empfindlichkeit, AV/IPC-Zyklen, Ressourcen und Empfänger-Seitenverhältnis erneut prüfen. Kein pauschales Absenken der Schwellen. Lange H.264-Stopps und Opus-Erststartauffälligkeit nicht behoben; D9d/e offen, D8e.6 weiterhin teilweise bestanden. Keine Produkt-/Netzfreigabe.


### D9c – CI und Hardwareprüfvorbereitung

Implementierungscommit a4bf1844fa65febddc4977d9d53be50f92dc5409, Python CI PR-Run 48136244900: 381/381 Tests je Python 3.11 (41,38 s) und 3.13 (41,09 s), Ruff-Lint erfolgreich, 88 Dateien korrekt formatiert. Push-CI 48136234012 ebenfalls erfolgreich. Kein nativer Hardwaretest.

Separater test_D9c.sh D9c-r1 (SHA256 01927fb75584350e1bacb676961b1dfd57814290232c69b374339f17a971446c), abgeleitet vom D8e6-r1-Runner, Standard 10 min, --minutes 1..120, --interval 1/2/5 s. Echte IPC-v5-Prozesse, keine direkten Grants, keine Aufzeichnung/Netzübertragung, natürliche oder kontrollierte Bewegung/Geräusche, mindestens ein vollständiger Zyklus und Ereigniszeitstempel beider Detektoren als Mindestabdeckung. Beaufsichtigter Laborbetrieb ohne Kind. Bestehende Abbruch-, Frische-, Cleanup- und Ressourcenprüfungen unverändert, auch bei erneutem DEGRADED keine nachträgliche Fehlerfreigabe. Prüft installierte feste Geometriekonstanten und validierte YAML; 23 Modulhashes inkl. neuer Geometrie, Kamera, Motion, AnalysisWorker und Config; Archiv babycam-D9c.*.tar.gz. geometry-log.json: tatsächliche Main/Lores/Raw-/Sensorgrößen aus libcamera-Log; fehlende oder abweichende Videokonfiguration verhindert observed_pass. Kein erneuter direkter ScalerCrop-/SPS-Nachweis im integrierten Runner; D9a-Hardwarebefund bleibt separat. Bash/Python-Syntax und lokaler Selbsttest bestanden; Logparser mit echten D9a-Logs aller drei Modi und D8e6-Log geprüft, nur Vollsensormodus akzeptiert. Zielhardwareprüfung offen. Kurzer kontrollierter Reiz im unteren/äußeren Bildbereich, danach Ruhe über 30-s-Hold, separater Geräuschreiz und erneut Ruhe empfohlen; keine quantitative Sensitivitäts- oder Nachtsichtabnahme. D9d/e offen; kein Merge/Deployment.
