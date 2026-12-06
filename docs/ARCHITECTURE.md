# Systemarchitektur

Version 0.2.1-dev -- Entwurf (D01--D19).

## System

Kinderclient → WLAN → Elternclient/App. Lokal mDNS und authentifiziertes Signaling; ICE/DTLS-SRTP für Medien und DataChannels. Bei Isolation optional externer WSS-Signaling-Dienst und coturn. Direktmodus: ein AP (bevorzugt Elternclient), übrige Geräte als Stationen. Ein einzelnes WLAN-Funkmodul erlaubt keinen garantiert nahtlosen Moduswechsel. Alarm bleibt während Wiederverbindung aktiv. Netzwerkmodus und Medienroute separat modellieren.

## Kinderclient

Pi Zero 2 W, IMX219 NoIR, INMP441, VEML7700, UPS HAT (D), zwei 21700-Zellen, GPIO-IR-Treiber. Raspberry Pi OS Lite (64 Bit, arm64), Debian 13 Trixie als Entwicklungsbasis (D11). Installation mit Raspberry Pi Imager und anschließendem Bash-Skript (D12). Python 3, Picamera2/libcamera, NumPy, ALSA, GStreamer/PyGObject, NetworkManager/D-Bus, systemd, YAML, cryptography. Keine Container oder Datenbank erforderlich.

### Stromversorgung (D02, beschlossen; nicht getestet)

Waveshare UPS HAT (D) direkt unter dem Pi Zero 2 W montieren. Pogo-Pins: physisch 2 (5 V), 9 (GND), 3 (SDA), 5 (SCL). Befestigung über die beiden GPIO-nahen Löcher (58 mm). Mechanische Passprobe T20 vor Inbetriebnahme: Kontaktlage, Federweg, Abstandshalter, Bauteilfreiheit und Stabilität prüfen. WLAN-Reichweite im montierten Zustand prüfen. Keine zusätzliche 5-V-Einspeisung. USB-C-Laden über die USV; Zelltyp, Revision, Schutz und Power-Path bleiben offen. Separate Montage mit USB-Stromkabel und I²C-Leitungen nur als Rückfalloption nach Prüfung.

### Prozesse

-   babycam-core: state_manager, event_manager, health_monitor; network/{wifi_manager,discovery,signaling,relay,provisioning}; security/{identity,pairing,authentication,peer_store}; hardware/{battery,ups_driver,light_sensor,ir_controller,buttons,status_leds}.
-   babycam-media: camera, audio, motion_detector, sound_detector, video_encoder, pipeline, webrtc_session, data_channel. Einziger Besitzer von Kamera und ALSA-Gerät. GLib/GStreamer-Thread mit kontrollierter Übergabe an asyncio; keine blockierenden Callbacks.
-   common: config, ipc, protocol, models, logging. Unix-Socket /run/babycam/media.sock, längenbegrenzte JSON-Nachrichten mit Version, Anfrage-ID, Timeout und Zustandsabgleich nach Neustart. Keine Rohmedien über IPC. Zugriff per Dateirechten.

### Medien

Picamera2 main 1920×1080 YUV420 25 FPS; lores 320×180 YUV420, Y-Kanal 10 FPS auswerten. 4 Kamerapuffer als Startwert. H264Encoder 3 Mbit/s, Baseline, IDR-Intervall 25, SPS/PPS wiederholen. Encoder → appsrc → queue → h264parse → rtph264pay → webrtcbin. Audio: alsasrc → audioconvert → audioresample → tee; Analyse via appsink; Sendepfad via valve → opusenc → rtpopuspay → webrtcbin. ALSA-Kanalformat des INMP441 prüfen. Gemeinsame monotone Zeitbasis, begrenzte Queues, frische IDR beim Start, PLI/FIR-Behandlung prüfen. Keine alten Puffer senden. WebRTC-Sitzung bleibt im Ruhezustand aktiv, keine Medien-RTP-Nutzdaten. Ein aktiver Zuschauer je Kamera zunächst; mehrere Kameras je Elternclient bleiben Pflicht.

Implementierungsstand Kamera: siehe [Kamera-Module](CHILD_CAMERA_MODULES.md) und [Laborprotokoll](CHILD_LAB_RESULTS_2026-12-01.md). Kamera-/Encoder-Module im Hardware-Kurztest erfolgreich; Bewegungserkennung V2 im Ruhe-/Bewegungs-Kurztest erfolgreich; synchrone Encoderstopps (~417 ms) verursachen Analyselücken. Laborversuch mit Lores-Callback und Analyseworker bei Standardstopp fehlgeschlagen (3 Lücken >350 ms). Detach-Laborversuch erfolgreich (max. Empfangslücke 127,7 ms, keine Neuinitialisierung); Abschaltreihenfolge in VideoEncoder mit Versionsschutz für Picamera2 0.3.39 übernommen, Integrationstest erfolgreich (max. Empfangslücke 125,4 ms, 663 gültige Analysen nach Warmup, keine Lücke >350 ms). Lores-Callback/Analyseworker als wiederverwendbares Modul implementiert; Lebenszyklus bleibt im Steuerthread. Lokaler Labormedienprozess mit validierter YAML-Konfiguration und MediaHealth: siehe [Medienprozess](CHILD_MEDIA_RUNTIME.md). 22 gezielte Softwaretests laut bisherigem Testprotokoll bestanden; lokaler Monitoring-Hardware-Kurztest am 03.12.2026 erfolgreich (ca. 10 Hz, max. Analyseabschlussabstand 170,3 ms, zwei Motion-Phasen, Exit 0). Ereignisgesteuerte Encodersteuerung im expliziten lokalen --lab-events-Modus implementiert (H.264 wird verworfen); 27 gezielte Softwaretests laut Testprotokoll bestanden, lokale Hardwareintegration am 03.12.2026 bestanden (Ruhe 0 Encoderzyklen; Bewegung 3 Ereignisse, 2 Encoderzyklen, Nachlaufverlängerung, max. Analyseabschlussabstand 174,5 ms). Siehe [Ereignissteuerung](CHILD_EVENT_ENCODING.md). Lokaler IPC-Labormodus implementiert: Core-Entscheidung über 100-ms-Anfrage/Antwort, MediaBridge mit 3-s-Freigabe, Statusalter maximal 1 s, Verbindungswechsel erzwingt OFF, lokale Analyse läuft bei gewöhnlichem IPC-Verlust weiter. Private Socket-Pfade und gleiche UID im Labor; getrennte Dienstkonten offen. Vollständige Software-CI (81 Tests je Python 3.11/3.13) erfolgreich, Zwei-Prozess-Hardware-Kurztest am 03.12.2026 in beobachteten Funktionen bestanden: 4 Encoderzyklen, 2 IPC-Verluste mit OFF nach 500/483 ms, Reconnect mit Restnachlauf, ca. 10 Hz und max. Analyseabschlussabstand 229,3 ms. Medienausfall bei laufendem Core und weitere Teilprüfungen offen. Siehe [IPC-Integration](CHILD_IPC.md). Reguläre autorisierte Empfänger-, Audio- und Netzwerkanbindung bleiben offen.

### Ereignisse und IR

Bewegung: adaptive Hintergrunddifferenz, ROI, Schwelle 18/255, 0,5 % geänderte Pixel, 200 ms Mindestdauer, Lernrate 0,02; globale Helligkeitsänderungen berücksichtigen. Laborrevision: 2 s Einschwingzeit, zeitliche Bestätigung über vorherigen Frame (0,5 s Fenster), Lernen auch bei statischer Szenenänderung; Empfindlichkeit für langsame Bewegung prüfen. VOX: 20-ms-Blöcke, RMS über 100 ms, −35 dBFS, adaptiver Abstand 10 dB, Hysterese 5 dB, Mindestdauer 200 ms. Alle Werte kalibrieren. Bewegung ODER Geräusch aktiviert beide Medien; 30 s Nachlauf ab letztem Ereignis; manueller Abruf mit 120-s-Lease. Kein Empfänger: lokale Erkennung bleibt aktiv. IR an unter 3 lx für 5 s, aus über 8 lx für 10 s; Hintergrund nach Umschaltung neu initialisieren, Audio bleibt aktiv. Sensorfehler melden; Rückfall über Kamerametadaten erst nach Prüfung.

### Zustände und Betrieb

System STARTING/READY/DEGRADED/SHUTDOWN; WLAN OFFLINE/CONNECTING/LAN/DIRECT_AP; Route NONE/DIRECT/RELAY; Medien STARTING/MONITORING/STREAMING/FAILED; Licht DAY/NIGHT; Akku Ladezustand und Warnstufe getrennt. READY nur bei gesunder Erkennung und autorisierter Verbindung. Kameraalter \>2 s, Audioalter \>1 s, IPC \>3 s, Akkuwerte \>30 s: Fehler melden. systemd Type=notify mit echter Fortschrittsprüfung, Restart, Dienstwatchdog 10 s, Systemwatchdog 15 s (prüfen). Begrenzte Neustarts dürfen Fehler nicht verschleiern.

### Dateisystem

/opt/babycam/ (Code), /etc/babycam/config.yaml (Hardware/Defaults), /var/lib/babycam/ (identity.key, identity.pub, peers.json, settings.yaml, battery_state.json), /run/babycam/ (IPC). Atomare Konfigurationswrites, Schema-Validierung, eingeschränkte Rechte. Journald ohne Medien oder Geheimnisse. Getrennte Dienstkonten als Härtungsziel; D-Bus-Rechte und Gerätezugriffe gezielt vergeben.

## Elternclient und Server

Elternclient: Display, Lautsprecher, unabhängige Alarmierung pro Kamera, Livebild, Akkustände, Ereignispriorisierung. Pi Zero 2 W + 5-Zoll-HDMI als Kandidat; Pi 4 als Alternative bei Mehrstream-Last. App Android zuerst, iOS später; Hintergrundalarmierung gesondert testen. Server: WSS-Signaling und coturn, TLS, kurzlebige TURN-Zugangsdaten, keine Medienentschlüsselung. Serverausfall darf LAN-Betrieb nicht beeinträchtigen. Details offen.

### Android-Client (D13–D15, D17/D18 vorgeschlagen)

Siehe [Android-Konzept](ANDROID_CLIENT.md): nativer Empfänger, Foreground Service als Sitzungsbesitzer, unabhängige Überwachung je Kamera. Direktmodus zusätzlich Kinderclient-AP mit Smartphone als Station vorgeschlagen; AP-Provisionierung und mehrere Stationen prüfen. Keine Änderung der verbindlichen Anforderungen oder Hardwareentscheidung.

Android-Laborprototyp: lokale Testquellen statt Netzwerk, 250-ms-Monitortick mit monotoner Uhr, eigener Service und zwei unabhängige Zustandsmaschinen; keine reale Betriebsbereitschaft. D16: GitHub-APK-Verteilung, siehe [Release-Anleitung](ANDROID_RELEASE.md). Kinderclient und Wire-Entwurf unverändert.

### Alpha-2-Netzwerk-Labor (D19, vorgeschlagen)

Android-MonitoringService erhält eine separate WSS-Transportquelle pro simuliertem Kinderclient, mTLS und WLAN-Bindung; externe Python-Simulatoren liegen unter simulator/. Keine Medien, keine Produkt-Identitäten, kein Relay. Interne Alpha-1-Simulation bleibt separat. Gemeinsame [Schnittstellenspezifikation](NETWORK_SECURITY_ALPHA2.md); erster Serverentwurf unter simulator/ mit einem asyncio-Prozess je Kamera, Docker-Hostnetz, expliziter LAN-Bindung und lokalem Unix-Socket; siehe simulator/README.md. Kein Produkt- oder Gerätefreigabenachweis.

Alpha-2-Abschnitt 3: Android-RemoteCamera mit eigenem WebSocketTransport je Peer, TLS vor Upgrade, WLAN-Bindung, begrenzte Reader-/Writer-/Watchdog-Threads, bestätigter Sendefortschritt und Status an gemeinsamen MonitoringService. Interne Simulation getrennt, manuelle IPv4, mDNS folgt. Siehe [ANDROID_NETWORK.md](ANDROID_NETWORK.md); keine Produktfreigabe.

### Externer Relay (Implementierungsentwurf)

Ein schlanker Container mit WSS-Rendezvous (aiohttp) und coturn, flüchtigem Zustand, statischer Labor-Zulassung und kurzlebigen TURN-Credentials. GHCR-Verteilung manuell. [Details](../server/README.md). Keine Änderung am lokalen Betrieb oder Alpha-2-Laborprofil. Produkt-Peer-Authentifizierung und Freigabe offen.

Coturn 4.19.2 aus festem Quellcommit im Multi-Stage-Docker-Build; nur benötigte Laufzeitbibliotheken, kein externer DB-Treiber. Ein Container und alle Client-Schnittstellen unverändert. [Builddetails](../server/turn/README.md).

Alpha-2-Abschnitt 4/5: Android DiscoveryManager/DiscoveryHints (NsdManager auf eindeutigem WLAN, manuelle IPv4-Fallback), bestehende provisionierte Serververwaltung, AlarmSettings/DiagnosticJournal. Adresshinweis getrennt von Authentifizierung; keine Wire-Änderung. Zwei neue echte Python-Interop-Tests, Gerätemessungen offen. [Geräteablauf](ANDROID_LAB_CHECKOUT.md).

## Audio-Laborintegration (03.12.2026)

Erste isolierte Stufe implementiert: ALSA-hw-Aufnahme via arecord-Pipe (S32_LE Stereo/48 kHz), linker Kanal, 20-ms-Blöcke, adaptive RMS-Geräuscherkennung und Audio-Fortschrittsüberwachung. ALSA-Formatprüfung am 04.12.2026 erfolgreich (adau7002, S32_LE Stereo/48 kHz, Exit 0); 20-ms-Perioden/80-ms-Puffer und isolierte 60-s-Aufnahme am 04.12.2026 erfolgreich (3000 Blöcke, max. Abstand 20,2 ms). VOX mit -35 dBFS ohne Auslösung, mit -60 dBFS 19 Aktivierungen/352 Blöcke; Hintergrunddrift bis -48,35 dBFS Auslöseschwelle. V2 mit robustem Warmup-Median, begrenztem Aufwärtslernen und Lernpause implementiert und 60-s-Hardware-Kurztest am 04.12.2026 bestanden (982 aktive Blöcke, 5 Aktivierungen, Schwelle ab 6,093 s in allen Logmeldungen -60 dBFS, max. Blockabstand 66,7 ms bereits in Startphase); weitere Kalibrierung und Ausfallprüfung offen; vollständige PCM-Bitbelegung und kombinierte Last offen; keine IPC- oder Kameraänderung, kein Opus oder Netzbetrieb. GStreamer-Zielarchitektur unverändert. Siehe [Audio-Laborintegration](CHILD_AUDIO.md).

## Gemeinsame AV-Laborintegration (04.12.2026)

--lab-av auf Core und Media: unabhängiger AudioWorker, MediaHealth erfordert beide Analysen; Audioalter max. 1 s, Fehler verriegelt. Core verknüpft Bewegung/Geräusch per ODER, Nachlauf ab jüngstem gültigem Ereigniszeitpunkt. IPC v2 explizit ohne Downgrade, v1-Kameramodus unverändert. Audio-Laborstandard -60 dBFS per optionaler sound_detection-Konfiguration; keine Rohmedien über IPC. H.264/PCM werden verworfen, Opus und GStreamer-Medienpfad bleiben offen. Software-CI 47320049694 bestanden (114 Tests je Python 3.11/3.13, Ruff); Kombinierter 300-s-Hardware-Kurztest in beobachteten Funktionen bestanden; gezielter ALSA-Prozessausfall am 04.12.2026 mit FAILED nach ca. 46 ms, Core UNKNOWN nach ca. 100 ms und Encoder OFF nach ca. 487 ms erfolgreich behandelt. Weitere Fehlerarten, Motion-only-Start aus OFF im AV-Modus, Ressourcen und Elternclientalarm offen; siehe [AV-Integration](CHILD_AV.md).

## Fehlertoleranter Medienbetrieb (R20, 04.12.2026)

Neue Zielanforderung ersetzt die gemeinsame Fehlerabschaltung als Produktziel; bisheriges IPC-v2-Laborverhalten bleibt historisch dokumentiert und im Code unverändert. Getrennte Gesundheits- und Encoderzustände für Audio/Video, DEGRADED bei Teilausfall, FAILED bei Totalausfall oder fatalem gemeinsamem Fehler. Gesunden Pfad bei isoliertem Fehler erhalten; kontinuierlicher Rückfallstream bei gültiger Autorisierung/Freigabe vorgeschlagen. Keine READY-Anzeige im Teilausfall. Unabhängige Lebenszyklen, Pfadfreigaben, begrenzte Wiederanlaufversuche und IPC v3 vorgeschlagen. Implementierung vor Opus/WebRTC, keine Hardwareänderung. Details [CHILD_MEDIA_RESILIENCE.md](CHILD_MEDIA_RESILIENCE.md).

Stufe 1 implementiert: explizites lokales --lab-resilience mit getrennten VideoDomain-/AudioDomain-Zuständen und eigenem Video-Steuerthread; normaler ODER-Nachlauf, DEGRADED mit kontinuierlicher lokaler Anforderung des gesunden Pfads, keine automatische Recovery. Video-H.264 wird verworfen; Audio nur Analyse (keine Opus-Kodierung). IPC v1/v2 unverändert, v3 offen. Feinere Trennung innerhalb eines Medienpfads und native Blockaden offen. Hardwaretest A (Audio-EOF, 1279 weitere Frames im selben Zyklus) und C (simulierter Videoausfall, 1999 weitere Audioblöcke) bestanden. B und D nach VOX-Kalibrierempfehlung -55 dBFS erfolgreich wiederholt: B startet H.264 aus OFF nach Audio-EOF (225 ms bis erstem protokolliertem Frame), 2093 Frames im Rückfall; D Nachlaufende und OFF bestätigt, danach >50 s beide Analysen aktiv. Der Nutzer bestätigte -55 dBFS für B und D; der Schwellenwert ist nicht im Log enthalten, Code-Default unverändert. Alle vier lokalen Kurztests bestanden, keine vollständige R20-Abnahme. CHILD_MEDIA_RESILIENCE.md.

## IPC v3 – R20 Stufe 2 (04.12.2026)

Implementiert: getrennte lokale Medienstatus und Freigaben im expliziten --lab-ipc-v3-Modus, Core entscheidet ODER/Nachlauf bzw. kontinuierlichen Rückfall; Video-Steuerthread prüft Bridge-Lease, Frische und eigene Health, erzwingt OFF-Abgleich je neuer Verbindung. Audiofreigabe zunächst logisch. Medienstatus auch bei Totalausfall abfragbar, solange gemeinsamer Prozess/IPC funktionieren. Keine Recovery oder Produktfreigabe; v1/v2/lokaler R20-Modus separat. [Details](CHILD_IPC_V3.md). Hardware-Kurztest 1 in beobachteten Funktionen bestanden: normaler ODER-Nachlauf, Audio-EOF mit 1906 weiteren H.264-Frames im selben Zyklus, IPC-Verlust/OFF nach 461 ms ab Disconnect, erneuter Zyklus nach Reconnect. Test 2: unerwarteter ALSA-Overrun beim Start, Rückfallvideo und Totalausfallstatus korrekt; Wiederholung Test 2 ohne Overrun: Videoausfall aus OFF, Audiofreigabe nach 206 ms, 3000 weitere Audioblöcke und IPC erhalten. Ergänzungstest bestanden: bei ACTIVE Video-Freigabe entzogen, OFF nach 459 ms, Kamera geschlossen nach 747 ms, 3000 weitere Audioblöcke, drei neue Geräuschaktivierungen im Core, IPC erhalten. Keine vollständige Abnahme.

## Unabhängige Medien-Recovery – R20 Stufe 3

Implementiert im expliziten --lab-recovery-Modus (lokales IPC v4). Je Pfad neue Hardware-/Analyseinstanz und monotone Generation nach bestätigtem Cleanup, nicht blockierende Wiederanlaufkoordination, maximal fünf Versuche mit 1/2/4/8/16 s Backoff, Budgetreset nach 60 s stabiler Analyse. Gesunder Pfad bleibt während RECOVERING verfügbar, 30-s-Recovery-Hold. Genauer Protokollstand, Sicherheitsgrenzen und Hardwaretests siehe [CHILD_RECOVERY.md](CHILD_RECOVERY.md). Historische Labormodi bleiben verfügbar, keine Produktfreigabe.

Recovery-Hardwareteilprüfung 04.12.2026: realer Start-Xrun automatisch behoben, gezielter ALSA-EOF bei ACTIVE nach 4,185 s bis gesunder Analyse ab SIGTERM, Video gen 1/cycle 1 erhalten, IPC epoch 1 erhalten. Video-Recovery aus OFF nach 3,604 s bis gesunder Analyse, H.264 ACTIVE nach 3,912 s, Audio gen 1 und IPC erhalten. Rückkehr zu IDLE und neue Ereignisaktivierung nachgewiesen. Video-Recovery aus ACTIVE am 05.12.2026 bestanden: OFF nach 462 ms, Kamera geschlossen nach 944 ms, neue Generation gesund nach 3,518 s, H.264 ACTIVE nach 3,882 s; Audio gen 1, vier neue Geräuschaktivierungen während Ausfall/Recovery, IPC epoch 1 erhalten. Weitere Randfälle offen. CHILD_RECOVERY.md.

Relay-Veröffentlichung ausschließlich für linux/amd64 (Nutzerentscheidung 05.12.2026). D11 für den Kinderclient bleibt unverändert. [Veröffentlichungsanleitung](../server/RELEASE.md).

## Medien-Diagnose und Startlastlabor (05.12.2026)

Optional --lab-recovery --lab-diagnostics: numerische Metriken je Generation, Ressourcenmessung separater Thread, 4-s-Startstaffel und ALSA-Puffervergleich 80/160/240 ms nur im Labor. IPC v4, Freigaben, Health-Grenzen und Standardwerte unverändert. [Diagnose und Abschlussplan](CHILD_MEDIA_DIAGNOSTICS.md). Zielhardwaretests offen.

Diagnose-Screening D1–D3 auf Zielhardware durchgeführt: video-first 80 ms mit 4-s-Staffel bisher geringster Audioempfangsabstand, höhere Videoanalyseabstände weiterhin innerhalb Health-Grenzen. D4-Bestätigung und produktive Startkoordination noch offen; Standardwerte unverändert. CHILD_MEDIA_DIAGNOSTICS.md.

D4-Bestätigung 05.12.2026 bestanden: video-first 80 ms mit 4-s-Staffel, Audioempfang max. 25,54 ms, beide MONITORING Median 6,065 s; parallel 145,21 ms / 3,334 s. Beide Varianten 20/20 fehlerfrei. Zustandsabhängige, zeitlich begrenzte initiale Koordination mit Audio-Start auch bei Videofehler vorgeschlagen; noch nicht implementiert oder bestätigt. CHILD_MEDIA_DIAGNOSTICS.md.

D4a: Dynamische initiale Koordination als explizite Recovery-Laborvariante implementiert (Nutzeranforderung): Bewegungsanalyse MONITORING vor Audioaufnahme; bei Videofehler oder begrenztem Timeout Audio trotzdem starten. Optionale `health.audio_start_timeout` (4 s Standard). Unabhängige Recovery, IPC v4 und Freigabegrenzen unverändert. Standardwechsel nach Hardwarevergleich; siehe CHILD_MEDIA_DIAGNOSTICS.md. Software-/Hardwareprüfung offen.

D4a regulärer Hardware-Startvergleich 05.12.2026 bestanden: je 20 dynamische/feste Starts ohne Xrun oder Recovery, dynamisch stets motion_healthy, beide MONITORING Median 5,210 statt 6,066 s, Audioempfang max. 28,90 ms, Analyse max. 237,12 ms. Software-CI 47520517224 erfolgreich (225 Tests je Python-Version). Timeout-/Videostartfehler-Fallback auf Hardware noch offen; Standard parallel unverändert. CHILD_MEDIA_DIAGNOSTICS.md.

D4b/D4c-Hardwaretests 05.12.2026: 5/5 Timeout-Startfreigaben (1 s), aber ein realer ALSA-Overrun während Kamerainitialisierung, Audio-Recovery erfolgreich; D4b nur teilweise bestanden. D4c 5/5 mit simuliertem initialem Videofehler, Audiostart 2–3 ms nach Injektionslog, Video-Recovery in 3,545–3,665 s, Audio gen 1 und IPC nach Erstverbindung erhalten. Alle zehn Läufe vollständiges Cleanup. Gezielter 4-s-Timeout-Test mit verlängertem Analyse-Warmup vorgeschlagen. Dynamisch/4 s/80 ms bleibt Kandidat, Standard parallel unverändert. CHILD_MEDIA_DIAGNOSTICS.md.

D4b.2 05.12.2026 bestanden: fünf dynamische Starts bei 4-s-Timeout und künstlich 5-s-Analyse-Warmup, Audiofreigabe 4000,206–4000,592 ms, beide MONITORING Median 6,089 s; kein Xrun/Recovery, vollständiges Cleanup. Audioempfang max. 84,56 ms (keine Pufferfüllungsmessung). D4b-Stressbefund mit 1 s bleibt offen; dynamisch/4 s/80 ms zur Standardübernahme im Recovery-Modus empfohlen, noch nicht umgestellt. D5–D8 offen. CHILD_MEDIA_DIAGNOSTICS.md.

D4.3 (05.12.2026, Nutzerfreigabe): dynamischer initialer Start als Standard im Recovery-Labormodus IPC v4, auch ohne Diagnose. Erprobte Koordination und 4-s-Timeout unverändert, ALSA 80 ms. Startgrund einmalig im Log; optionale Vergleichsvarianten und Ressourcendiagnose erhalten. IPC erst nach beiden Startanforderungen, keine Änderung der Recovery-/Freigabegrenzen oder älteren Labormodi. Software-/Hardware-Regression für Standardwechsel offen. CHILD_MEDIA_DIAGNOSTICS.md.

D4.3 Software-CI 47560755541 für Commit 9eac47d bestanden: je 229/229 Tests unter Python 3.11 (18,97 s) und 3.13 (18,62 s), Ruff-Lint und Formatprüfung erfolgreich (67 Dateien). Vier zusätzliche Testfälle gegenüber 225, einschließlich Default-Timeout-Validierung und Recovery-Integration ohne Diagnose. Zielhardware-Regression des neuen Defaults bleibt offen. Kein Merge/Release/Deployment oder Produktfreigabe.

D4.3 Hardware-Regression am 05.12.2026 bestanden: fünf reguläre Recovery-Starts mit implizitem dynamischem Standard ohne Diagnose, 5/5 motion_healthy, Media MONITORING Median 5,188 s, Core 5,272 s, beide Generationen 1, kein Xrun/Recovery, IPC epoch 1 bis regulärem Testende, Cleanup laut Skript bestätigt, 10/10 Throttling 0x0. Keine periodischen Metriken; Encoder durchgehend OFF. D4b-Stressbefund bleibt offen; Startdiagnose im vorgesehenen Umfang abgeschlossen, D5 folgt. Keine Produktfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D6b–f Hardwareprüfung 06.12.2026 bestanden: 7/7 Teiltests, 99/99 Prüfungen, mit D6a 111/111. Totalausfall mit IPC epoch 1 erhalten; Budgetreset nach 60,012 s, Backoffs 1,040/2,013/4,042/8,011/16,039 s, EXHAUSTED gen 6 mit weiterlaufendem Video. Core-Pause 8 s, beide Freigaben widerrufen, gesunde Kamera bleibt OFF bis Reconnect epoch 2. Verspäteter Core, Media-Neustart am selben Socket bei laufendem Core und IPC-v3-Ablehnung erfolgreich. Kein unerwarteter Xrun/Fehler, 28/28 finale/Restart-Cleanup-Nachweise, 14/14 Throttling 0x0. D6a–f im definierten Umfang abgeschlossen, D6g gezielte Softwareprüfung noch offen, danach D7. Keine vollständige Produktabnahme; nur Dokumentation. Details CHILD_MEDIA_DIAGNOSTICS.md.

D6g 06.12.2026 bestanden: zehn zusätzliche Softwarefälle für permanente Initialisierungsfehler, EXHAUSTED/BLOCKED, Cleanup-Barriere, alte IPC-Epoch und veraltete Einzel-/Gesamtstatus. CI 47663706659 (eb647e0) je 239/239 Python 3.11/3.13, Ruff und 67 Dateien bestanden. Vorherigen Testaufbaufehler durch zu große Fake-Clock-Zeitverschiebung korrigiert; keine Laufzeitcode-/Konfigurationsänderung. D6 im definierten lokalen Laborumfang abgeschlossen, D7 (30 min/2 h) folgt. Keine vollständige Produktfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D7b 06.12.2026: 2-h-Medienlauf unter natürlicher Haushaltslast vollständig durch Rohlogs belegt, 40 Encoderzyklen/159748 Frames, ca. 88 % Encoderlast im nominalen Messfenster, 25,000 fps, Analyse 10/50 Hz, keine ungeplante Recovery/Xruns, gen 1/epoch 1, finales Worker-Cleanup bestätigt. Media-RSS +272 KiB (5-min-Mediane), Swap 0, Tmax 54,23 °C. Ein Clipping-Sample; Runner-Abschluss fehlt, nur initiales Throttling 0x0, keine weiteren Marker/Exitcodes/End-Konfigurationsprüfung. Ursache des Runner-Abbruchs offen; formaler D7-Abschluss nicht bestätigt, D7a nicht separat ausgeführt. Nachträgliche Rohlog-Auswertung, Systemlogs/Throttling prüfen, keine 2-h-Wiederholung allein wegen unregelmäßiger Reize empfohlen. Keine Laufzeitcodeänderung oder Betriebsfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D7-Nachtrag 06.12.2026: Nutzer schloss SSH kurz nach Start; Runner-Verlust plausibel, kein OOM-Kill laut Nutzer. Boot 16:08:22 vor Test, nachgereicht get_throttled=0x0 im selben Boot. Technische Dauerlaufprüfung abgeschlossen, formaler Runner-Nachweis weiterhin unvollständig (Exitcodes/Endhash/Marker fehlen; Clipping 1, D7a nicht separat). D8 folgt separat; keine Betriebsfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D8a (06.12.2026): separater Branch feature/child-media-components auf PR-33-Basis 2c9dd88. Entwurf für getrennte Quellen-/Analyse-/Encoderzustände, selektive Recovery und explizit versionierte Freigaben; IPC v4 bleibt unverändert. CHILD_MEDIA_D8.md enthält Arbeitspakete D8a–e. scripts/check_d8.sh prüft GStreamer-/PyGObject-Verfügbarkeit und synthetischen Opus-Rundlauf ausschließlich lokal; Zielhardwaretest offen. Kein Runtime-Umbau, keine neue verbindliche Entscheidung, keine Betriebsfreigabe.
