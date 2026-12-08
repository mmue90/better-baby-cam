# D9 – Kamerabildausschnitt und verbleibende Medienvalidierung

Stand 08.12.2026. R01 geändert: großer unverzerrter Bildausschnitt vor festem Full-HD-Format. D8e.6 teilweise bestanden; lange H.264-Stopps/Statusalterung und sporadischer Opus-Erststartfehler bleiben offen. T18 entfällt.

| Phase | Aufgabe | Status |
|---|---|---|
| D9a | Vollständigen 2×2-Binning-Sensormodus und H.264-Hardwareencoder prüfen | Runner vorbereitet, Hardware offen |
| D9b | Kameraprofile/Auflösung konfigurierbar machen | Entfallen, Nutzerentscheidung; ID reserviert |
| D9c | Gewählte feste Kamerakonfiguration integrieren, Motion/ROI anpassen | Offen |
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
