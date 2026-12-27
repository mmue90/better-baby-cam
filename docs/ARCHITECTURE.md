# Systemarchitektur

## I4.6 – experimentelle Transportbereitschaft

Bei ausdrücklicher Auswahl hält babycam-media pro Empfänger eine eigene
WebRTC-Pipeline. Bis zu zwei Empfänger teilen die bedarfsgesteuerten Encoder.
Ein Verteiler prüft pro Übergabe Spur und Generation. Je Empfänger existieren
eigene Fristen und native RTP-Sperren. Die Erkennung läuft lokal weiter.
Android hält Factory, PeerConnection und Vorschau im Vordergrund bereit.
Lokale UDP-Kandidaten werden vor dem Ereignis gesammelt. Trickle ICE wurde
bewertet und zurückgestellt, weil nachgereichte Kandidaten eine zusätzliche
authentifizierte, sitzungsgebundene Adressprüfung erfordern und beim warmen
Start keine Aushandlung mehr anfällt. Kein STUN/TURN in diesem Laborprofil.
Keine Änderung an GPIO, Stückliste oder dediziertem Elternclient.

### I4.5 – explizite Laborintegration

Im Standardmodus bleiben die bisherigen Dienste ohne Netzwerkzugriff für Media.
Der Betreiber kann im Labor zwei Laufzeitkonfigurationen aktivieren. Core bildet
bei aktuellem Ereignis und Sitzungsnachweis IPC-v5-Anfragen. Media prüft den
Nachweis unabhängig, einschließlich Ereigniskennung, Empfänger und Sitzung.
In discard zählt die Prüfsenke kodierte Daten im RAM. In webrtc prüft der
Media-Dienst zusätzlich die festgelegte Android-Identität per mTLS. Nur dann
kann er die Encoder aktivieren. Vor READY bleibt das Live-RTP-Gate zu.
Ein einziger ComponentRuntime besitzt Kamera und Mikrofon, der bestehende
Statuskanal bleibt unabhängig vom WebRTC-Thread. Android öffnet die Vorschau
nur nach Zustimmung im Vordergrund. Der Moduswechsel startet die Dienste neu.
In discard und webrtc startet die GStreamer-Vorbereitung vor ALSA.
D10c liefert native Aufnahme, PCM-Übergabe, Opus und im Netzbetrieb
Audio-appsrc und RTP-Gate. H.264 bleibt hardwarekodiert. Der einmalige
D10c-Referenzstart mit verschobenem Quellenstart entfällt im Dauerbetrieb.
Die Analyse läuft durch. Das Signaling bleibt unverändert.
Keine Änderung an GPIO, Stückliste oder elektrischen Schnittstellen.

Vorschlag für das Labor, keine neue Produktentscheidung. Grenzen sind der
einzelne Empfänger, gemeinsames A/V-Profil und erneuter Aufbau nach 60 s.
Siehe [Prüfplan](I45_TESTPLAN.md).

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

Picamera2 main 1920×1080 YUV420 25 FPS; lores 320×180 YUV420, Y-Kanal 10 FPS auswerten. 4 Kamerapuffer als Startwert. H264Encoder 3 Mbit/s, Baseline, IDR-Intervall 25, SPS/PPS wiederholen. Encoder → appsrc → queue → h264parse → rtph264pay → webrtcbin. Audio: alsasrc → audioconvert → audioresample → tee; Analyse via appsink; Sendepfad via valve → opusenc → rtpopuspay → webrtcbin. ALSA-Kanalformat des INMP441 prüfen. Gemeinsame monotone Zeitbasis, begrenzte Queues, frische IDR beim Start, PLI/FIR-Behandlung prüfen. Keine alten Puffer senden. WebRTC-Sitzung bleibt im Ruhezustand aktiv, keine Medien-RTP-Nutzdaten. Mindestens zwei gleichzeitig aktive Elternclients je Kinderclient gemäß R21; mehrere Kameras je Elternclient bleiben gemäß R15 Pflicht. Ein-Empfänger-Laborstufen erfüllen R21 noch nicht.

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

D8a Zielhardware 06.12.2026 bestanden: GStreamer 1.26.2, sieben Plugins vorhanden, synthetischer 2-s-Opus-Rundlauf mit EOS/NULL in 0,22749 s gst-launch-Ausführungszeit (nicht Codec-Latenz). PR #33 gemergt, D8-Branch mit main abgeglichen, PR #34 Entwurf. D8b.1 isolierte Komponentenmonitore/PCM-Queues implementiert, 18 neue Tests; CI 47691912893 je 257/257 Python 3.11/3.13, Ruff/70 Dateien bestanden. Noch keine Laufzeitintegration oder selektive Recovery, keine IPC-/Konfigurationsänderung, kein Deployment. D8b.2 folgt, siehe CHILD_MEDIA_D8.md.

D8b.2 (06.12.2026): eigenständiger AudioSourceWorker/VoxWorker mit begrenzter PCM-Übergabe, unabhängigen RecoveryPath-Budgets und Quell-/VOX-Generationsabgleich. 11 zusätzliche Tests mit simulierten Quellen und echten Threads. Bestehende IPC-v4-Laufzeit und Konfiguration unverändert; noch keine CLI-/Hardwareintegration oder Opus-Ausgabe. CI-Nachweis im PR #34, Details CHILD_MEDIA_D8.md. Keine Betriebsfreigabe.

D8b.3 (06.12.2026): eigenständiger VideoComponents-Laborbaustein, dauerhafter Kamera-Callback, separater Motion-Worker mit 2-Frame-Queue, selektive Motion-/Encoder-Recovery, explizites Encoder-OFF, Quellgeneration und kurze lokale Laborfreigabe. Gemeinsame native Hardwaredomäne bei unbestätigtem Cleanup gesperrt. Neun neue Softwaretests; CI-Nachweis im PR #34. Noch keine CLI-/IPC-/Hardwareintegration, keine Netzfreigabe. Details CHILD_MEDIA_D8.md; D8c folgt.

D8c.1 (06.12.2026): IPC-v5-Schema mit sechs Komponenten, Statushistorie, epoch-/quell-/encodergebundener einmaliger Freigabe und expliziter OFF-Quittierung; Core-Entscheidung mit Analyse-/Encoder-/Quell-Fallback und Nachlauf. Vorhandener Unix-Socket-Server um expliziten v5-Dispatch erweitert, v1–v4 unverändert. CHILD_IPC_V5.md beschreibt Vertrag und notwendige D8c.2-Laufzeitadapter. Simulierte Status-/Socket-Tests; CI-Nachweis im PR #34. Keine CLI-/Hardwareintegration, Opus oder Netzfreigabe. D8c.2 offen.

D8c.2 (06.12.2026): gemeinsame v5-Laborlaufzeit mit dynamischem Start, echten Fortschrittszeitpunkten, reservierten H.264-Token, expliziter Core-/Media-CLI --lab-ipc-v5, Reconnect/Lease und Cleanup. Zehn Integrationstests; CI-Nachweis im PR #34. Opus UNAVAILABLE, DEGRADED/FALLBACK und Core Exit 1 erwartet; H.264 nur lokal verworfen. Zielhardwareprüfung offen; D8d folgt nach Smoke-Test. Keine Änderung von IPC-v4-Modus, Konfiguration oder Produktfreigabe. Details CHILD_IPC_V5.md.

## Mehr-Empfänger-Betrieb (R21, 07.12.2026)

Entwurf: lokale Erkennung, Kamera und Mikrofon bleiben gemeinsam; bevorzugt nur einmal H.264 und Opus encodieren und die codierten Medien an getrennte WebRTC-Sitzungen verteilen. Pro autorisiertem Elternclient eigene ICE/DTLS-SRTP-/DataChannel-Sitzung, Heartbeat-/Alarmzustände, begrenzte Warteschlangen, Wiederverbindung und Live-Lease. Ein langsamer, abgemeldeter oder widerrufener Peer darf den anderen nicht blockieren. Ereignisse und Gesundheitszustände an beide verbundenen autorisierten Elternclients senden; Medien bei Ereignis oder individueller Live-Anforderung an die berechtigten Empfänger. Ein Stop-/Timeout-Ereignis eines Peers beendet nicht die Übertragung an den anderen berechtigten Peer. Keine Rohmedien über IPC, keine Medienaufzeichnung. Die vorhandene Core/Media-IPC-Verbindung bleibt eine lokale Steuerverbindung; deren Ein-Client-Limit ist nicht mit der Anzahl externer Elternclients gleichzusetzen. Bei zwei Empfängern mit 3 Mbit/s Video ist der nominelle Video-Uplink etwa 6 Mbit/s vor Audio und Protokoll-Overhead. Encoder-/RTP-Topologie, IDR-Anforderungen, Staukontrolle, Bandbreitenanpassung, Ressourcen und Sicherheit auf dem Zielgerät prüfen. Im Direktmodus ein AP und alle weiteren Geräte als Stationen; Ausfall des AP bleibt gemeinsame Fehlerdomäne und muss alarmiert werden. Keine Umsetzung bestätigt.

## Konfiguration und Provisionierung R22/R23 (beschlossen, 07.12.2026)

Ein gemeinsamer Configuration Manager im Core validiert und autorisiert WLAN-/BLE-Anfragen, verwaltet Revisionen und atomare Benutzereinstellungen, koordiniert Media-Übernahme und NetworkManager-Profilwechsel mit Rückfall. Bluetooth LE über BlueZ/GATT als temporärer Setup-Transport; bestehende Gerätekopplung und Identitäten verwenden, Erstkopplung gesondert absichern. Physischer Start per Pairing-Taste ab 8 s, Zeitlimits und Berechtigungen gemäß CONFIGURATION_PROVISIONING.md. Keine gleichzeitige AP/STA-Fähigkeit voraussetzen. Detailspezifikation und Tests offen. R24 (Captive Portal) ist zurückgestellt; kein Browser, Proxy oder Portal-Anmeldeworkflow in der aktuellen Phase. WLAN-Assoziation, lokale Peer-Erreichbarkeit und Internet-Erreichbarkeit bleiben getrennte Zustände, damit lokaler Betrieb ohne Internet möglich bleibt. [Konzept](CONFIGURATION_PROVISIONING.md). Kein Laufzeitcode geändert.

D8d (07.12.2026): lokale GStreamer-Opus-Kodierung im IPC-v5-Labor, eigene PCM-Queue und Encoder-/Recovery-Token, separate Codec-Worker, keine Medienaufzeichnung/Netzausgabe. Initialer Warmup ohne künstlichen Recovery-Hold. Softwaretests mit Codec-Double; CI-Nachweis im PR #34. Native Python-GStreamer-/Zielhardwareprüfung und D8e offen. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d.2-Nacharbeit (07.12.2026): Opus-vor-H.264-Core-Freigabestaffelung, expliziter STOPPING-Status, begrenzte IDLE-Stopptransaktion ohne künstlichen Recovery-Hold, echte Fortschrittszeitpunkte nach nativen Operationen, PTS-/Start-/Stoppdiagnosen. Sechs neue Regressionstests; CI-Nachweis im PR #34. Frische-/PTS-/Lease-Grenzen unverändert; echte Fehler weiterhin sichtbar, keine neue Freigabe ohne sichere OFF-Quittierung. Zielhardwarewiederholung offen; v5 Media/Core gemeinsam aktualisieren. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d.2 (07.12.2026, Nutzerentscheidung): H.264 vor Opus bei gemeinsamem Start, danach einmalige GStreamer-Vorinitialisierung (GI/init_check/Plugin-Laden, keine Pipeline oder PCM). Video bei Vorbereitung/Fehler weiterhin verfügbar, keine neue Freigabe bei unbestätigter Vorbereitung. Separates Vorbereitungsbudget 5 s, alle bisherigen Encoder-/Frische-/Lease-/Puffergrenzen unverändert. Softwaretests und Hardwarevergleich, Details CHILD_IPC_V5.md. Keine Produktfreigabe.


### D9 – Änderung des Kamerabildfelds (08.12.2026)

Die oben dokumentierte 1920×1080-Konfiguration ist der implementierte D8-Referenzstand, nicht mehr die verbindliche Zielauflösung. R01 priorisiert unverzerrtes großes Bildfeld; Kandidat 1640×1232 2×2-Binning mit Main 1640×1232 bzw. 1440×1080 als Rückfall und Lores 320×240, 25 FPS. Hardwarevalidierung D9a vor fester Integration; keine konfigurierbaren Kameraprofile oder Zoom (D9b gestrichen). Empfänger müssen das tatsächlich ausgehandelte Seitenverhältnis unverzerrt darstellen. D9c–e offen, keine Laufzeitänderung. Siehe CHILD_CAMERA_D9.md.

D9c: feste Vollsensor-Geometrie im Kinderclient implementiert (1640×1232 Main/Sensor, 320×240 Lores, ScalerCrop 8/8/3280/2464, 25 FPS, vier Puffer). D8-Geometrie oben ist historischer Referenzstand. Gemeinsame Y-Kanal-Kopie und Motion/ROI-Form angepasst, Schwellen und Encoder unverändert. CI/Hardware offen; keine Betriebsfreigabe.


09.12.2026 – Elternclient-Alarmregel: Bei einem bestehenden DEGRADED-Zustand löst der Elternclient den zugehörigen aktiven Medienfehleralarm erst aus, wenn der Zustand mindestens 1,000 s ununterbrochen anhält. Die Regel betrifft nur diesen Alarm, nicht die unmittelbare wahrheitsgemäße Statusanzeige, Diagnose, Ereignisbenachrichtigung, Medienfreigabe, Recovery oder andere Fehler-/Verbindungs-/Akku-Alarme. Keine Lockerung von Frische-, Lease- oder Authentifizierungsgrenzen.

Umsetzungsvorschlag: gleicher Alarmfilter für dedizierten Elternclient und Smartphone-App, getrennt je Kinderclient/Sitzung, monotone Zeit ab erstem gültigen DEGRADED-Status; Wiederholungsmeldungen starten den Timer nicht neu, bestätigte Erholung vor 1 s löscht ihn, getrennte Phasen nicht addieren, Sitzung/boot_id-Wechsel verwerfen alte Timer. Unbekannter/veralteter Status ist nicht gesund und folgt der eigenständigen Verbindungs-/Fehlerlogik. Statuswechsel zeitnah übertragen und an der Alarmgrenze hinreichend aktuelle gültige Zustandsinformation sicherstellen; reine Stille beweist kein fortbestehendes DEGRADED. Bei zu langsamer Statusübertragung muss die zuverlässige Unterdrückung kurzer Phasen geprüft werden. Keine Wire- oder Laufzeitänderung in diesem Schritt.

D9d zurückgestellt, D9e gezielte lokale Medienregression. Keine Änderung von IPC/Wire-Code.

Android 09.12.2026: Navigation/Präsentation und vom MonitoringService geführtes flüchtiges Ereignisjournal nach APP_REQUIREMENTS.md; getrennte Text-Ereignisbenachrichtigungen. Native Empfängerbasis A3a (libwebrtc, EGL/DecoderFactory und recvonly SDP-Offer), explizit ohne ICE/Signaling/Medien bei gestoppter Überwachung. D10a-Kinderclient-Anbindung mit authentifiziertem Signaling und Prüfung nativer ICE-Routen als nächste Stufe. Keine IPC-/Wire-Änderung, keine echte Betriebsbereitschaft. [ANDROID_WEBRTC_LAB.md](ANDROID_WEBRTC_LAB.md).

A3b (10.12.2026): expliziter Einmal-Sender im Simulator-Labor verwendet ausschließlich D10a-Synthesepipeline. Direkte TLS-1.3-Verbindung mit Labor-PKI/ALPN und SDP-Offer/Answer, separates natives UDP-Host-ICE/DTLS-SRTP; Android MediaLabReceiver zählt Frames und Opus-Fortschritt. Kein IPC-/Produkt-Wire-Wechsel. Routenbegrenzung und Grenzen siehe [ANDROID_A3B_MEDIA_LAB.md](ANDROID_A3B_MEDIA_LAB.md).

Android-Identitätsupdate (10.12.2026): unveränderter V1-Speichervertrag, Altbestandsprüfung vor Ersteinrichtung, redigierte Fehlerkategorien und nicht geheime Diagnosemarkierung; kein automatischer Schlüssel-/Dateiersatz. Echte Android-Emulator-Update-Regression mit altem Alpha-4-Code und neuem Build. [ANDROID_LAB_IDENTITY.md](ANDROID_LAB_IDENTITY.md).


### D10c – Encoderanbindung im bestehenden Medienprozess (15.12.2026)

Opt-in `ComponentRuntime(encoded_output=True)`: Kamera → H.264-Hardwareencoder → EncoderSession und ALSA → gemeinsamer Capture-Worker → VOX/OpusWorker. Beide kodierten Ausgaben → `RuntimeEncodedOutput` innerhalb von babycam-media; je Pfad IPC-Epoch/Generation plus lokale Sitzungslease, begrenzte RAM-Queues, gemeinsame MONOTONIC-Zeitbasis (Video SensorTimestamp, Audio ALSA-Schätzung), kein zweiter Hardwarebesitzer. Die lokale Prüfsenke zählt und verwirft, kein Netzwerk. Standard-IPC-v5 bleibt unverändert. Sitzungsauthentifizierung/Signaling, appsrc/RTP-Gate, Status für getrennte Ausgabeprobleme, unabhängige Elternclient-Alarme und Mehrfachsitzungen folgen; keine Produktfreigabe. Details: [CHILD_WEBRTC_D10.md](CHILD_WEBRTC_D10.md).


### D10c – Runtime-WebRTC-Adapter (15.12.2026)

Implementiert im Aufgabenbranch: bestehende Encoder → RuntimeEncodedOutput → RuntimeWebRtcOutput → D10c-appsrc/Payloader → RealRtpGate (zusätzlich PTS-gebundene Generation/Freigabe) → Peer/webrtcbin. Vorlauf aus demselben Encoderpfad, gemeinsame monotone Live-PTS über Ereigniszyklen, kein weiterer Hardwarebesitzer. Lokaler RTP-only-Empfänger per 127.0.0.1 und direkter In-Process-SDP-Übergabe; keine externe Sitzung. Keine Änderungen am IPC-v5-Wire-Vertrag oder Android-ALPN. Native Prüfung, authentifizierte externe Sitzungssteuerung, Alarm-/Status- und Mehrfachsitzungsintegration offen. Siehe CHILD_WEBRTC_D10.md.


### D10c – authentifizierter Android-Runtime-Vergleich (15.12.2026)

Implementiert im Aufgabenbranch: lab.runtime_sender authentifiziert genau einen Android-Laborempfänger vor ComponentRuntime-Start, startet separaten babycam-core mit begrenztem --lab-continuous über privaten IPC-v5-Socket. Medien-Hauptthread besitzt vorhandene Hardware/Supervisor; RuntimeAndroidSession besitzt Peer und TLS-Kanal im Transportthread, nutzt RuntimeEncodedOutput und RuntimeWebRtcOutput ohne zusätzliche Hardwarequelle. Lokaler Prime, profilgenaues READY und konkrete IPC-Epoch/Generationen, Alive-Lease 5 s; DONE erst nach Transport-/Core-/Hardware-/IPC-Cleanup. Vorläufiger kontinuierlicher Einmal-Labortest, keine produktive Core-Sitzungsverwaltung, kein ALPN-/Wire-/APK-Wechsel. R10/R20/R21-Produktintegration, Zielhardwareprüfung und Alarmierung offen. Details CHILD_WEBRTC_D10.md.

### D10c – getrennte Runtime-Transportworker (15.12.2026)

Schritt 1 der Rückstauanalyse: Android-Runtime-Sitzung startet nach READY zwei unabhängige appsrc-Worker (ein Schreiber je Track). EncoderSession und OpusWorker bleiben Producer der begrenzten RuntimeEncodedOutput-Queues; je Track 5-ms-Poll/Retry, eigene Pending-/PTS-/Metrikzustände. Sitzungsbesitzer überwacht Peer/TLS/Route/Lease ohne Medienpump. Gemeinsame RTP-Autorisierung und IPC-v5-Freigaben unverändert. Gate-/Lease-Widerruf vor Worker-Join (gemeinsam 2 s), Peer-NULL erst nach Join; Timeout verhindert Cleanup-Bestätigung/DONE. Alter Pump für isoliertes Loopback und Tests bleibt. Hardwarewirkung offen, Producer-Weckung und R20/R21-Produktverhalten offen.

### D10c – Producer-Weckung der Transportworker (15.12.2026)

Schritt 2: RuntimeEncodedOutput verwendet trackbezogene Condition unter bestehendem Queue-Lock; akzeptiertes Angebot bei leer->nicht leer benachrichtigt genau den Track. Prädikat unter demselben Schloss verhindert verlorene Weckung. Worker warten bei leerer Queue bis zur Benachrichtigung, mit 100-ms-Fallback; ausstehende AU bei nativer Kapazität weiter im bisherigen 5-ms-Retry. Kein neuer Queue-/Hardwarebesitzer, keine zusätzliche Threadinstanz, keine Änderung des IPC-/RTP-Vertrags. Stop und Sitzungsende wecken beide Waiter, Join vor Pipeline-NULL unverändert. Alter Pump und lokale Labore unverändert. Software-/Hardwareprüfung getrennt; Durchsatzwirkung offen.

### D10c – optionale Runtime-Transportdiagnose (15.12.2026)

Schritt 5a: --profile-transport nur im Android-Runtime-Labor. Begrenzte PTS-Korrelation (128 je Track) von submit über appsrc/Parser/RTP-Guard bis webrtcbin-Eingang; optionale native Pad-Probes, keine Änderung der Topologie. Threadlokale RTP-Callback-Wand-/CPU-Zeit und verschachtelte Gate-/Runtime-/IPC-Lock-Warte-/Haltedauer. Keine Nutzdaten/absoluten Zeitstempel im Bericht. Finaler Ressourcen-Snapshot auch bei kurzem Livebetrieb. Native Durchsatzmessung und gezielte Optimierung offen; zusätzliche Profil-Overheads beachten.

### D10c – Motion-Isolationslabor (16.12.2026)

Expliziter --lab-no-motion im authentifizierten Android-Runtime-Vergleich: kein MotionWorker/RecoveryPath/Detektor und keine Luma-Kopie, weiterhin echter Kamerafortschritt und unveränderte Kamera-/Encoder-/Audiopfade. Motion UNAVAILABLE/lab_motion_disabled, Core DEGRADED/FALLBACK, unveränderte Grants. Audio-Startup nutzt vorhandenen Timeout-Fallback. Core-Sonderabschluss nur bei explizitem begrenztem kontinuierlichem Labor und frischen übrigen Komponenten/aktiven Encodern. Default, Wire-Vertrag und produktive Anforderungen unverändert; Hardwarebefund offen.

### D10c – gemeinsame RTP-Fragmentdiagnose (16.12.2026)

--trace-fragments in beiden D10c-Android-Sendern: gemeinsamer FragmentTrace, ein Vorlauf und acht Live-AUs, AU-Metadaten vor appsrc und native Push-Bestätigung, vorhandenes RTP-Gate entry/admit/drop plus optionale Video-Sink-Probe. Begrenzte skalare Paket-/Marker-/Zeit-/Sequenzsprungstatistik, kein neuer Medienpfad, Thread oder Wire-Vertrag. Diagnose unabhängig von --profile-transport und --lab-no-motion, standardmäßig deaktiviert. Zielhardware offen.

### D10c – VOX-Isolationslabor (16.12.2026)

--lab-no-vox unabhängig von --lab-no-motion im begrenzten authentifizierten Android-Runtime-Labor. AudioComponents startet nur die echte Aufnahmequelle, keinen VOX-Worker/Detektor/PCM-Verbraucher; Opus bleibt aktiv. Startup-Barriere nutzt gesunden Capture-Fortschritt statt VOX-Initialisierung; Audio-Startregel bleibt. VOX UNAVAILABLE/lab_vox_disabled, Core DEGRADED, unveränderte Grants. Exakter Laborabschluss für erwartete Analyse-Abschaltungen, keine fiktive Gesundheit oder Produktoption. Native Prüfung offen.

### D10c – Referenz-Startreihenfolge (16.12.2026)

--lab-reference-start im begrenzten Android-Runtime-Labor: vorhandene kurze Kamera-/H264-Vorlaufprobe sicher beendet und synthetischer Opus-Prime; keine laufende Runtime während Verhandlung. Nach READY lokale Output-Sitzung/Transportworker, dann Besitzerthread Kamera/Core/IPC starten. Video-Grant bei geplant fehlendem Audio, Audioquelle erst nach bestätigtem ersten Video-appsrc-Push, danach normale Opus-Freigabe. Gemeinsame IPC-Epoch und erste Grants je Track einmalig gebunden; keine Freigabeausnahme, keine PTS-/Wire-Änderung. Startup 7 s zusätzlich zu unveränderter Lease/Heartbeat/Android-Frist. Default unverändert, Hardwareprüfung offen.

### D10c – Erweiterte Start-/Fragmentdiagnose (16.12.2026)

--trace-fragments erweitert auf Prime plus 32 Live-AUs (max. 33 Records; ersetzt früheres 8-AU-Limit). Gemeinsamer Trace für Runtime-Besitzer, IPC-Bridge, Audioquelle, Opus, Transport und Gate; einmalige monotone Start-/RTP-/Fehlerzeitmarken, Prozess-CPU-Phasen, je Track erste Kapazitätsblockade und erster endgültiger Kapazitätsfehler mit AU-Ordinal/relativer PTS. Referenz verwendet gleiche Diagnose ohne IPC-spezifische Ereignisse. Keine neuen Medienpuffer, Threads, Start-/Freigabe- oder Wire-Regeln. Hardwareprüfung offen.

### D10c N4 – optionaler C-Audiopfad im Android-Labor

Nur mit --native-audio, --rtp-gate native und --lab-reference-start.
Der authentifizierte Besitzer wählt vor dem Komponentenstart einmalig die
Implementierung. Keine zweite Mikrofonöffnung, kein automatisches Umschalten.
Der kurze synthetische Vorlauf bleibt unverändert.

1. C verwaltet pro Opus-Generation vier PCM-Blöcke mit je 960 Mono-Samples.
   Eine monotone Condition-Variable weckt den Verbraucher. Ein Überlauf
   verriegelt die Queue. Schließen verwirft wartende Daten und weckt den Leser.
2. C öffnet und konfiguriert das ALSA-Gerät im Aufnahmethread, liest
   Teilblöcke bis 960 Frames, wählt den S32LE-Kanal und berechnet die
   Aufnahmezeit aus Ringposition und monotonem Zeitstempel. Nach der
   Python-Gesundheitsprüfung geht der native Block direkt in die C-Queue.
   VOX erhält bei Bedarf eine eigene unveränderliche Kopie.
3. Der Opus-Worker behält Start, Freigabeprüfung, Aufrufreihenfolge und
   Fortschrittskontrolle. C prüft den Bus und übernimmt PCM-Push und
   Opus-Pull über GstApp inklusive Pufferbesitz, Caps und Zeitgrenzen.
4. Kodierte Pakete durchlaufen als unveränderliche Bytes die bestehende
   Python-Prüfung und Ausgangsqueue. Nach der PTS-Registrierung schreibt C
   den GstBuffer in audio_encoded. Das native RTP-Gate prüft die Freigabe
   erneut. Die Steuerung, IPC und der Videopfad bleiben unverändert.

Der Pfad verwendet Kopien an den Besitzgrenzen. Es gibt keine Garantie für
eine geringere CPU-Zeit oder Latenz. Die Messung erfolgt gegen N3.1.

### I4.6.10 – Netzwerk- und Transportdiagnose im Labor

Der Kinderclient protokolliert je Bestätigung Warte-, Prüf-, Sperr- und
Schreibzeiten. Die Routenprüfung läuft nach READY in einem eigenen Thread.
Der Medienverteiler nutzt weiterhin die gemeinsame Sperre für den
Freigabezustand. Die Signalisierung wartet darauf begrenzt. Die native
Videospur teilt RTP-Listen auf und strebt 400 µs Paketabstand an.
Das ist keine garantierte Rate auf dem Funkkanal. Audio nutzt eine eigene
Spur und bis zu vier 20-ms-Blöcke im nativen Opus-Eingang. Die Messung
auf dem Zero 2 W muss Latenz, Last und Auswirkungen großer IDRs prüfen.

Android protokolliert je Kinderclient-Lauf von der Anwahl bis zum
Überwachungsende. Der asynchrone Schreiber bündelt alle 250 ms,
die Warteschlange fasst 512 Einträge. Messlücken werden bei erneut
erfolgreichem Schreiben markiert. Prozessabbruch kann den letzten
Block verlieren. WLAN und Systemwerte werden sekündlich abgetastet,
RTCStats bei verfügbaren Messungen ungefähr zweimal pro Sekunde.
Der Einzelexport im RAM bleibt für eigenständige Labortests verfügbar.

### I4.6.11 – Wiederanlauf pro Spur, Labor

Die GStreamer-Appsrc-Übergabe bleibt in C. Die I4.6-Warteschlangen verwalten
Reihenfolge, Sequenz, Alter, Zeitstempel, Belegungsgrenzen und Laufzeitwerte
in C. Python hält die zugehörigen unveränderlichen Bytes je Slot am Leben.
Die Python-Strukturprüfung, Ereignisbindung, Verteilung und native RTP-Prüfung
bleiben bestehen. I4.5 behält die bisherige Python-Warteschlange.

Ein Übergabefehler schließt die betroffene Quellspur für ihre Empfänger.
Eine lokale Übergaberevision kann bei fortbestehender Autorisierung neu
beginnen. Kein neuer Encoder- oder Sitzungstoken wird dadurch erzeugt.
Ein ausbleibender Fortschritt am RTP-Ausgang schließt dagegen nur die Spur
des betroffenen Empfängers. Audio zählt Pakete, Video abgeschlossene Bilder
über RTP-Marker. Warnung nach 120/250 ms und Versuch nach 250/500 ms
(Audio/Video), anschließend maximal ein Watchdog-Versuch je Sekunde.
Ab 1000 ms wird degraded protokolliert. Das ersetzt keine Alarmentscheidung
im Core. Die vorhandene Alarmregel bleibt unverändert. Hardwarewerte offen.

### I4.6.12 – Übergabe pro Empfänger und Spur

Im Laborprofil prüft Python Einheit, Sitzung, Generation und Empfänger beim Angebot und übergibt die Daten direkt an C. Keine gemeinsame Python-Abholschleife mehr. Die Aufsicht prüft weiterhin Fristen und RTP-Fortschritt. Pro Ziel und Spur übernimmt ein bedarfsgestarteter GThread die Entnahme und appsrc-Ausgabe. Ein GstBuffer gehört bis zur Übergabe der jeweiligen Warteschlange. Maximal 16 Opus-Pakete oder acht H.264-Einheiten je Spur, höchstens 32 KiB bzw. 4 MiB in der Warteschlange, zuzüglich der Einheit in Bearbeitung und nachgelagerter GStreamer-Puffer. 320 ms rechnerische Kapazität bei 20/40 ms, keine zugesicherte Überbrückungsdauer. Pro zusätzlichem Empfänger steigen Kopieraufwand und Speicherbedarf.

Nur im Bereitschaftsprofil startet der H.264-Verbraucher den Encoder selbst. Vor Stopp und Kamerafreigabe muss er beendet sein. Fehler beim Aufräumen sperren den Neustart. Geräteprüfung mit Picamera2 0.3.39 offen.

### UPS-2 – R14 im Labor

Ein optionaler Dienst babycam-ups liest alle fünf Sekunden per Linux-SMBus das Konfigurations- und Busspannungsregister des INA219 auf Bus 1, Adresse 0x43. Er nutzt keine externen Messprozesse. Die Auswertung folgt dem [TI-Datenblatt](https://www.ti.com/lit/ds/symlink/ina219.pdf) mit vier Millivolt pro Schritt ab Bit 3. Nur kontinuierliche Busmessung mit gesetztem Bereitschaftsbit und ohne Überlauf. Bei fehlendem Bus bleibt der Hilfsdienst aus. Die Messung liegt außerhalb der Medien- und Heartbeat-Schleifen.

Vorläufiges Labormodell für 1S-Spannungen, linear 3000–4200 mV, auf 0–100 % begrenzt. Werte außerhalb 2500–4300 mV werden verworfen. Median der letzten drei Messungen, bei zwei der kleinere Wert. Fehler leeren die Historie. Diese Zuordnung ist keine kalibrierte Restkapazität. Last, Temperatur und Laden beeinflussen das Ergebnis. Zelltopologie und Hardwareabnahme offen. Keine Laufzeitprognose.

UPS-2 liest zusätzlich im Modus 7 das vorzeichenbehaftete Register 1. Laut [Schaltplan](https://files.waveshare.com/wiki/UPS-HAT-D/UPS_HAT_%28D%29_Schematic.pdf) liegen R20 und R21 parallel (50 mΩ). 10 µV je Schritt entsprechen 0,2 mA. IN+ liegt auf Zellseite. Die Zuordnung in [UPS_TESTPLAN](UPS_TESTPLAN.md) ist eine zu prüfende Annahme für diese Revision. Die Netzschätzung setzt einen laufenden Pi ohne zweite Einspeisung voraus. Bei fehlender Strommessung bleibt die Spannung separat nutzbar.

Drei gültige ungefilterte Messungen unter 10 % bei Entladung ab 50 mA lösen eine Nachprüfung aus. Drei direkte Messungen im Abstand von fünf Sekunden müssen den Befund bestätigen. Regulär etwa 20 Sekunden ab erstem Befund. Bei fortlaufender Entladung erneute Prüfung möglich. Kein Schreiben an den MCU, keine Trennung des Akkus, keine automatische Wiedereinschaltung.
