# Kinderclient – Audiointegration Stufe 1 (03.12.2026)

Status: implementierter isolierter Laborpfad; Software-CI bestanden; ALSA-Format-/Pufferprüfung und 60-s-Audioaufnahme auf Zielhardware bestanden; VOX V2 im 60-s-Hardware-Kurztest mit -60 dBFS erfolgreich; weitere Kalibrierung/Abnahme offen. Aufbau auf feature/child-ipc. Kein READY, kein Netzverkehr, keine Aufzeichnung und kein automatischer Encoderstart. Die getestete Kamera-/IPC-Pipeline bleibt unverändert. Kein Einsatz am Kind.

## Hardware und Treiber

INMP441: 3,3 V (nicht 5 V), GND gemeinsam, L/R an GND (linker Slot), SCK an BCM18 (Pin 12), WS an BCM19 (Pin 35), SD an BCM20 (Pin 38). 3,3 V z. B. Pin 1, GND z. B. Pin 6; BCM21 bleibt gemäß GPIO-Mapping unbenutzt (physischer Pin 40). Nur stromlos verdrahten; Breakout auf vorhandene Abblockung und SD-Pulldown prüfen (Datenblatt empfiehlt 100 kOhm an SD). Keine GPIO-Neubelegung und keine Änderung der BOM. GPIO21 ist die BCM-Nummer, nicht physischer Pin 21.

INMP441 liefert I2S mit 24 Bit, zwei 32-Bit-Zeitschlitzen (64 BCLK je WS-Periode). 48 kHz ergibt BCLK 3,072 MHz. Direkte S32_LE-Stereoaufnahme als Laborannahme, nur aktiven linken Kanal extrahieren, keine Mischung mit unbestücktem Slot. ALSA-Datenformat und Ausrichtung sowie tatsächliche Pegel auf Pi prüfen.

Overlay-Kandidat adau7002-simple: vorhandener Capture-only-Treiber für einen PDM/I2S-Konverter mit kompatiblem I2S-Eingang am Pi; kein physischer ADAU7002 erforderlich für diesen Versuch. Nicht als Herstellerfreigabe für INMP441 verstehen. Alternative googlevoicehat-soundcard belegt zusätzlich GPIO16 laut Overlay-Quelle; nicht parallel konfigurieren. Quellen:
- https://invensense.tdk.com/wp-content/uploads/2015/02/INMP441.pdf
- https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.18.y/arch/arm/boot/dts/overlays/adau7002-simple-overlay.dts
- https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.18.y/arch/arm/boot/dts/overlays/googlevoicehat-soundcard-overlay.dts
- https://manpages.debian.org/bookworm/alsa-utils/arecord.1.en.html

## Software

audio.py: AlsaCapture startet arecord ohne Shell, explizites hw-Gerät, S32_LE, 48 kHz, Stereo, gewünschte Periode 960 Frames, Puffer 3840 Frames. Raw-PCM ausschließlich über Pipe im RAM, exakt 7680 Byte pro gelesenem Block, danach Kopie von 960 Monosamples. Timeout 1 s für vollständigen Block; EOF und XRUN (arecord --fatal-errors) sind Fehler. Keine Aufzeichnung. Cleanup SIGTERM, bei Timeout SIGKILL. ALSA-Periodengröße und Rate müssen auf Zielhardware geprüft werden. Keine Hardware-Zeitstempel in diesem Laborbackend, keine Aussage zu AV-Synchronität. GStreamer-alsasrc/tee/valve/Opus bleibt Zielarchitektur, arecord ist hier ein isolierter Referenztest, keine Produktarchitekturänderung.

sound_detector.py: DC-Entfernung pro 20-ms-Block, normierte Energie über 5 Blöcke (100 ms RMS), dBFS mit numerischer Untergrenze -120. Zwei Sekunden Warmup (100 Blöcke) in ruhiger Umgebung. Auslöseschwelle max(absolute Schwelle, Hintergrund + 10 dB), standardmäßig -35 dBFS; 10 aufeinanderfolgende Blöcke oberhalb (200 ms Blockzeit); Abschalthysterese 5 dB. Hintergrund in Warmup schnell, unterhalb der Auslöseschwelle langsam nachgeführt, bei aktiver Erkennung eingefroren. --threshold erlaubt Kalibrierung der absoluten Mindestschwelle (-90 bis -10 dBFS). RMS in dBFS ist nicht Schalldruck in dB SPL; kein automatischer Verstärker, keine Schrei-/Spracherkennung. Dauergeräusch beim Warmup kann die Erkennung beeinträchtigen; Empfindlichkeit für kleine/leise Ereignisse und Hintergrundgeräusche testen.

audio_health.py: tatsächlich gelesene Blöcke, max. Empfangsabstand, Timeout 1 s, 50 aufeinanderfolgende intern konstante Blöcke als Fehlerindikator für stummen/falschen Kanal, Clipping-Zähler. Fehler bleibt gespeichert. Kein Nachweis einer akustisch funktionierenden Mikrofonkapsel allein durch Datenfluss; physischer Geräuschtest nötig. Kein unabhängig laufender Watchdog; Blockade außerhalb read() nicht garantiert erkannt.

## Zielhardwareprüfung

Pi stromlos verdrahten. Vor Konfigurationsänderung:
    uname -r
    arecord -l
    dtoverlay -h adau7002-simple
    grep -nE '^[[:space:]]*(dtoverlay|dtparam|\[)' /boot/firmware/config.txt

Falls kein konkurrierendes I2S-Soundcard-Overlay vorhanden und das Overlay lokal existiert, config.txt sichern, unter [all] einmalig dtoverlay=adau7002-simple ergänzen; keine anderen Einträge ersetzen. Neustart. Danach:
    arecord -l
    arecord -L
    arecord -D hw:CARD=adau7002,DEV=0 -v --dump-hw-params -f S32_LE -c 2 -r 48000 -t raw -d 2 /dev/null

Gerätenamen ggf. anhand arecord -l anpassen. Bei Abweichung keine automatische Formatkonvertierung, erst Diagnose. Nicht als root aufnehmen; Berechtigungen prüfen.

Windows: git fetch origin; git switch feature/child-audio; git pull --ff-only; scp -r child-client babycam@babycam-child-01.local:~/
Pi: sudo bash ~/child-client/scripts/install.sh (keine automatische Boot-Konfiguration).
    set -o pipefail
    timeout --kill-after=5s 90s /opt/babycam/venv/bin/python ~/child-client/scripts/test_audio.py --device hw:CARD=adau7002,DEV=0 --duration 60 2>&1 | tee ~/babycam-audio.log
    echo "Exit-Code: $?"

Erste 10 s ruhige Umgebung, 10–20 s normale Sprache oder gleichmäßiges Geräusch, 20–35 s Ruhe, 35–45 s erneut Geräusch, Rest Ruhe. Keine Lautstärkesteigerung am Kind. Erwartet: etwa 50 Blöcke/s, 100 ungültige Warmup-Blöcke, endliche plausible Pegel, Ruhe False, Geräusche True bei ausreichender Amplitude, anschließend False, kein Timeout/konstanter Kanal/Clipping, Exit 0. Bei zu niedrigen Pegeln zunächst Werte auswerten, Schwelle nicht blind ändern. Exit 0 allein ist kein VOX-Nachweis. Log enthält nur Pegel/Zähler, keine PCM-Daten.

## Ausblick

Nach Bestätigung der Hardware: gemeinsame Audio-/Kameraüberwachung, Audiozustand und Geräuschereignisse über versioniertes IPC-Schema, ODER-Entscheidung im Core, Audio- und Video-Nachlauf, GStreamer/Opus mit 48 kHz/mono/32 kbit/s, Medienzeitbasis, Ressourcenmessung und Ausfalltests. Vorhandenes IPC v1 bleibt unverändert. T07/T17/T22 und O03/O07 offen. Keine neuen verbindlichen Entscheidungen oder Test-IDs.

## Software-CI

Run 47046083093 zum Codecommit d42400c: Python 3.11/3.13, Ruff-Lint erfolgreich, 45 Dateien korrekt formatiert, je 91/91 Tests bestanden (1,98/2,16 s). Zehn zusätzliche Audiotests mit synthetischen PCM-Daten und simuliertem ALSA-Prozess. Zwei initiale Lint-/Formatbefunde korrigiert, keine Prüfregeln abgeschwächt. Kein Hardwaretest. PR #12 als Entwurf gegen feature/child-ipc; kein Merge.

## ALSA-Hardware-Teilprüfung 04.12.2026

Kernel 6.18.65+rpt-rpi-v8. Vor Aktivierung keine Capture-Geräte, Overlay adau7002-simple vorhanden. Nach Neustart Karte 0 adau7002, Gerät 0 bcm2835-i2s-adau7002-hifi; vc4hdmi Karte 1. pinctrl: BCM18–21 ALT0 (PCM_CLK, PCM_FS, PCM_DIN, PCM_DOUT); externe Verdrahtung nicht anhand des Logs verifizierbar. Direkte 2-s-Aufnahme nach /dev/null erfolgreich (Exit 0), RW_INTERLEAVED, S32_LE, 2 Kanäle, exakt 48000 Hz, monotone Zeitstempel, msbits=20, Periode 6000 Frames (125 ms), Puffer 24000 Frames (500 ms). Treiber meldet 20 signifikante Bits entsprechend ADAU7002-Codecdeklaration (.sig_bits = 20, siehe https://linux.googlesource.com/linux/kernel/git/tiwai/sound/+/refs/heads/for-next/sound/soc/codecs/adau7002.c); tatsächliche PCM-Bitbelegung/akustische Funktion des INMP441 daraus nicht nachgewiesen. Keine Änderung der Skalierung. Nächster Test mit 960/3840 Frames wie im Laborskript; diese kleineren Puffer sind noch nicht auf Zielhardware verifiziert. Pegel, Kanalwahl, VOX, Ausfallverhalten und Ressourcenmessung offen. Nur Dokumentation geändert; keine Freigabe.

## Audio-Labortest und kleine ALSA-Puffer, 04.12.2026

Nutzerprotokoll: arecord mit --fatal-errors, --period-size=960, --buffer-size=3840, S32_LE Stereo/48000 Hz und 5 s nach /dev/null erfolgreich, Exit 0. Tatsächliche Parameter 960 Frames/20 ms, 3840 Frames/80 ms, avail_min=960, monotone Zeitstempel, msbits=20. Isolierter test_audio.py --channel 0 --threshold -35 --duration 60: 3000 Blöcke (50 Hz, 2.880.000 Monosamples), 2900 gültig, 0 aktiv, max. Empfangsabstand 20,2 ms, 0 als übersteuert gezählte Samples, keine gemeldeten Aufnahmefehler, Exit 0. Initialisierung nach 2,028 s. Erster RMS-Wert -9,61 dBFS, Ursache offen (Starttransient oder akustisches Ereignis); keine Auslösung im Warmup. Nach Warmup überwiegend Ruhepegel ca. -76 bis -65 dBFS, höchste protokollierte RMS-Probe -43,72 dBFS bei t=43,488 s. Pegelanstiege in vorgesehenen Sprachphasen stützen akustische Grundfunktion, tatsächliche Sprachzeitpunkte nicht unabhängig gemessen. Keine erfolgreiche VOX-Auslösung mit -35 dBFS; kein Nachweis der Erkennungslatenz. Periodische Berichte sind keine vollständige Pegelverteilung. Hintergrundschätzung steigt in geplanten Sprachphasen bis etwa -52 dBFS, weil unterhalb der Auslöseschwelle weiter gelernt wird. Nächster Kalibrierlauf mit --threshold -60 (nur CLI-Testwert, kein neuer Standard), gleiche 60-s-Abfolge, möglichst vergleichbarer Abstand/Lautstärke. Effektive Schwelle max(-60, Hintergrund+10); Hintergrundanpassung, Fehlauslösungen und Wiederabfall prüfen. Falls nötig robustere Baseline und zusätzliche Diagnose über alle Blöcke implementieren. Keine Änderung der PCM-Skalierung aufgrund msbits; vollständige Bitbelegung und elektrische Prüfung offen. Kombinierte Last, Mikrofonfehler, IPC-Audiozustände und Opus offen. Nur Dokumentation geändert, keine Betriebsfreigabe.

## Zweiter VOX-Kalibrierlauf und Revision V2, 04.12.2026

--threshold -60, 60 s: 3000 Blöcke, 2900 gültig, 352 aktiv (7,04 s), 19 Aktivierungsphasen, max. Empfangsabstand 20,3 ms, Clipping-Zähler 0, Exit 0. Vor 10 s keine Aktivierung; 10–21 s 11 Phasen/209 Blöcke, 21–35 s keine, 35–46 s 7 Phasen/82 Blöcke, 46–60 s eine Phase/61 Blöcke (49,888–51,108 s). Letzte Aktivierung außerhalb der geplanten Sprachphase nicht eindeutig als Fehlalarm einzuordnen. Tatsächlicher Sprachbeginn nicht gemessen. Erstblock -23,07 dBFS, Ursache offen. Hintergrund von -70,15 dBFS (35,648 s) auf -58,35 (45,368 s), wirksame Schwelle -60 auf -48,35 dBFS. Geräuscherkennungsgrundfunktion nachgewiesen, unerwünschte Hintergrunddrift nicht akzeptiert. Keine Aussage über Erkennungsquote oder akustische Auslösungsverzögerung.

V2 implementiert in sound_detector.py: Warmup weiterhin 100 Blöcke, erste 10 bei Hintergrundschätzung ausgelassen, Median der restlichen 90 RMS-Pegel. Aufwärtslernen maximal 0,01 dB pro 20-ms-Block (0,5 dB/s bei 50 Hz), nur unterhalb Auslöseschwelle minus 5 dB, nach 100 inaktiven Blöcken ohne Schwellenüberschreitung bzw. aktives Ereignis. Abwärtslernen wie bisher mit 0,01 pro Block bei inaktiver Erkennung; bei aktiver Erkennung bleibt Hintergrund eingefroren. 100-ms-RMS, 200-ms-Bestätigung, 10-dB-Abstand und 5-dB-Hysterese unverändert. Absolute Schwelle -60 nur Kalibrierparameter, Default -35 unverändert. Fünf neue synthetische Regressionstests (Starttransient, Anstiegsbegrenzung, schwellennahes Geräusch, wiederholte Ereignisse, Wiederaufnahme/Abwärtslernen). Hardwaretest V2 offen. CI-Lauf 47316860304: 95/96 Tests unter Python 3.13, Ruff erfolgreich; schwellennaher Test hatte den Anstieg von 0,02 dB während des 100-ms-RMS-Fensterübergangs nicht berücksichtigt. Test präzisiert (maximal 0,05 dB beim Übergang, danach konstante Baseline), keine Algorithmusänderung. CI-Lauf 47317031633 zum Testcommit 585b6c7 vollständig bestanden: je 96/96 Tests unter Python 3.11/3.13 (1,85/2,49 s), Ruff-Lint und 45/45 formatierte Dateien. Höhere Empfindlichkeit kann mehr Hintergrundereignisse auslösen, Anpassung bei dauerhaft lauter Umgebung langsamer; Warmup in ruhiger Umgebung weiterhin erforderlich. Nächster Test: gleicher 60-s-Ablauf mit -60 und V2; anschließend längere Sprach-/Ruhephase. Keine Änderung der Audioaufnahme, Kamera oder IPC; keine Betriebsfreigabe.

## VOX-V2-Hardware-Kurztest, 04.12.2026

Nutzerprotokoll des dritten 60-s-Tests mit -60 dBFS: 2998 Blöcke, 2898 gültig, 982 aktiv (19,64 s, 33,89 % der gültigen Blöcke), maximaler Empfangsabstand 66,7 ms, Clipping-Zähler 0, Exit 0. Erstblock bei 0,073 s, Initialisierung bei 2,073 s; maximale Lücke bereits vor erster periodischer Meldung bei 1,093 s erreicht, danach nicht erhöht. Ursache nicht gemessen; kein Nachweis verlorener PCM-Samples. Gegenüber V1 352 aktive Blöcke (7,04 s) ungefähr Faktor 2,79, aber keine kontrollierte akustische Erkennungsquote. Fünf Aktivierungsintervalle 11,133–12,073 s (47 Blöcke), 12,353–13,853 s (75), 14,153–20,233 s (304), 35,833–46,253 s (521), 49,213–49,913 s (35). Summen stimmen mit Abschlusszähler überein. Letzte Aktivierung außerhalb der geplanten Sprachphase nicht eindeutig als Fehlalarm einzuordnen. Kein unabhängiges Geräuschprotokoll. Hintergrund vor erster Sprachphase -71,74 dBFS bei 10,133 s, bei erster Aktivierung -71,52 und bis Ende 20,233 s unverändert; vor zweiter Phase -72,03 bei 35,453 s, bei Aktivierung -72,01 und bis Ende 46,253 s unverändert. Alle protokollierten Schwellen ab 6,093 s -60 dBFS. V1 zuvor Anstieg der Schwelle auf -48,35 dBFS. V2-Kurztest der Grundfunktion und Hintergrundstabilität bestanden. -60 dBFS bleibt Labor-Kalibrierwert, Default -35 unverändert. Längerer Sprach-/Ruhetest, reproduzierbare Empfindlichkeit/Fehlalarmrate, Audio-Ausfalltests, Ressourcen, PCM-Bitbelegung, kombinierte Kamera-/Audio-/IPC-Integration und Opus offen. Nächste Entwicklungsphase kombinierte Medienüberwachung und IPC-Audiozustände; längere Geräuschprüfung vor bzw. im Rahmen der Integration. Keine Programmlogik geändert, kein neuer Test-ID, keine Betriebsfreigabe.

Gemeinsame AV-Laborintegration auf Folgebranch feature/child-av implementiert: [CHILD_AV.md](CHILD_AV.md). -60 dBFS vorläufiger AV-Konfigurationsstandard; isoliertes Skript unverändert. Kombinierte Hardwaretests offen.

## Kalibrierung -55 dBFS, 04.12.2026

150-s-Lauf VOX V2, Nutzer beschreibt 10–60 s vorsichtige Bewegung zur Simulation von Bettdeckenrascheln und sonst in Ruhephasen Sitzen/Atmen. 60–80 s leise und 80–100 s normale Sprache gemäß Testanleitung. 7500 Blöcke, 7400 gültig, 142 aktiv (2,84 s), 12 Aktivierungsphasen sämtlich zwischen 80,708 und 98,868 s, max. Empfangsabstand 36,1 ms, Clipping-Zähler 0, Exit 0. Keine Aktivierung in Ruhe, Raschelphase oder vorgesehener leiser Sprachphase. Höchste periodisch protokollierte RMS-Werte nach Warmup: 2–10 s -63,87; 10–60 s -53,35; 60–80 s -52,20; 80–100 s -44,94; 100–150 s -54,64 dBFS. Keine vollständige Pegelverteilung; kurze Schwellenüberschreitungen reichen ohne 200-ms-Bestätigung nicht aus. Schwelle ab 5,048 s in allen Logmeldungen -55 dBFS, Hintergrund am Ende -72,49. Zielkonflikt: Rascheln/Atmen im Kurztest unterdrückt, leise Sprache nicht erkannt. -55 als lokaler Laborwert für R20-Tests B/D geeignet, kein endgültiger Produktstandard. Für spätere Kalibrierung Zwischenwert -57 dBFS unter identischem Abstand, wiederholte leise Lautäußerungen/Rascheln/Ruhe prüfen; keine Garantie besserer Trennung. Bei weiter überlappenden Pegeln Blockdiagnostik und ggf. spektrale Merkmale untersuchen; keine ungeprüfte Unterdrückung relevanter Geräusche. Keine Code- oder Defaultänderung, keine Freigabe.

IPC-v3-Test 2 am 04.12.2026: erster protokollierter unerwarteter ALSA-Overrun in Startphase, mindestens 192,931 ms laut arecord, fataler Abbruch nach 9 Analyseblöcken. 80-ms-ALSA-Puffer, 20-ms-Periode. Überlappende Kamera-Initialisierung mögliche Lastursache, nicht nachgewiesen. Fehler sichtbar und verriegelt; Video-Rückfall funktioniert. Wiederholung ohne Änderung; bei erneutem Xrun reproduzierbare Startlast-/Pufferdiagnose. Kein stilles Ignorieren oder automatische Wiederherstellung bisher. Details CHILD_IPC_V3.md.

Wiederholung IPC-v3-Test 2: kein erneuter Overrun, 4500 Audioblöcke (3000 nach Videoausfall), max. Empfangsabstand 134,2 ms aus Startup. Clipping-Zähler 1 bei erster MONITORING-Meldung, danach konstant. Ursache des vorigen Xruns und des einzelnen Clipping-Befunds nicht nachgewiesen; keine Puffer-/Schwellenänderung, unabhängige Recovery weiterhin geplant.

IPC-v3-Ergänzungstest: 4501 Blöcke insgesamt, +3000 nach Videoausfall aus ACTIVE, drei neue Sound-Aktivierungen auch im Core; max. Empfangsabstand 120,1 ms, Clipping 0, kein erneuter Overrun. Ursache des einmaligen Start-Xruns weiterhin offen, keine Pufferänderung.

Recovery-Test A 04.12.2026: erneuter realer Start-Xrun (mind. 109,972 ms), EOF 14:41:13,050, nach 3,153 s gesunde Analyse gen 2; 38 Blöcke in gen 1. Gezielter SIGTERM später während laufendem H.264: gen 2 mit 1996 Blöcken, zweiter Backoff 2 s, gen 3 HEALTHY nach 4,185 s, logische Freigabe nach 4,340 s ab Signal. Neue Sound-Ereignisse und normaler Nachlauf bestätigt; gen 3 final 3789 Blöcke. Videozyklus erhalten. Test B Audio gen 1 mit 6000 Blöcken, keine protokollierten Fehler. Wiederkehrendes Startlastproblem diagnostizieren, Ursache nicht belegt; 80-ms-Puffer und VOX unverändert. Recovery kein Ersatz für Vermeidung der Xruns. Max-Gap/Clipping im aktuellen Recovery-Log fehlen.

Recovery-Ergänzung B 05.12.2026: Audio gen 1 durchgehend gesund, 7499 Blöcke in 150 s, vier neue Sound-Aktivierungen während Videoausfall und Wiederanlauf (alle im Core sichtbar). Kein erneuter protokollierter Xrun. Frühere Startup-Xrun-Ursache weiterhin offen; Max-Gap/Clipping fehlen im aktuellen Log. Keine Änderung der Aufnahmekonfiguration.

Diagnoselabor 05.12.2026: optionale ALSA-Puffer 80/160/240 ms bei unveränderter 20-ms-Periode und --fatal-errors; 4-s-Startstaffel separat vergleichbar. Numerische Empfangs-/Fertigstellungsabstände und Clipping je Generation. Keine dauerhafte Konfigurationsänderung, Xrun-Ursache nicht bestätigt. Messplan CHILD_MEDIA_DIAGNOSTICS.md.

D0/D2a 05.12.2026: 80/160/240-ms-Puffer exakt ausgehandelt, 20-ms-Periode, S32_LE Stereo 48 kHz, msbits 20; alle isolierten 3-s-Aufnahmen Exit 0. Parallel 80 ms: ein Xrun in fünf Läufen, Audio gen 2; 4 ohne Fehler, Clipping 0 laut CSV. Empfangsabstände 130,7–258,6 ms, nicht identisch mit Hardwarepufferbelegung. Startlast-/Puffervergleich offen, Ursache und Fehlerzeitpunkt aus CSV nicht verifizierbar. CHILD_MEDIA_DIAGNOSTICS.md.

D1–D3: isolierte Audioaufnahme 5/5 regulär, max. Empfang 35,8 ms; audio-first 80 max. 172,20 ms, video-first 80 max. 23,61 ms, parallel 160/240 max. 141,24/134,92 ms, jeweils 5/5 ohne Xrun laut CSV. D2a-Xrun (mind. 8,197 ms) während libcamera-Initialisierung vor Kamera-/Encoderstart, Recovery 3,133 s ab EOF-Log, neue Generation max. 27,517 ms. Video-first 80 ms für D4 vorgeschlagen; keine Standardänderung.

D4: je 20 weitere Starts parallel/video-first 80 ms ohne Xrun/Recovery/Clipping, Audioempfang max. 145,21 vs. 25,54 ms; alle Cleanup bestätigt und Throttling 0x0. Video-first 80 ms jetzt 25/25 fehlerfrei im Screening+Bestätigung, parallel 24/25. Kein Beweis langfristiger Ausfallfreiheit; dynamische Startkoordination vorgeschlagen, keine Pufferänderung.

D5 (06.12.2026): 6 Teiltests bei -55 dBFS/50 cm, alle Media Exit 0, kein Xrun/Recovery, vollständiges Cleanup, 10556 H.264-Frames; D5a bestanden, D5g technische Dauerlast bestanden (24,998 fps), Ereignistrennung D5b/c/d/e teilweise bzw. nicht eindeutig (vorzeitiger HOLD und zusätzliche Motion). Gezielte Wiederholung nach IDLE/OFF und kontrollierter Umgebung empfohlen. Nutzerentscheidung: -55 dBFS beibehalten, keine -57-Vergleichskalibrierung; D5f nicht ausgeführt, Empfindlichkeits-/Fehlalarmnachweis offen und spätere Anpassung bei Bedarf. Keine Code-/Konfigurationsänderung, keine Betriebsfreigabe. CHILD_MEDIA_DIAGNOSTICS.md.
