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

### Ereignisse und IR

Bewegung: adaptive Hintergrunddifferenz, ROI, Schwelle 18/255, 0,5 % geänderte Pixel, 200 ms Mindestdauer, Lernrate 0,02; globale Helligkeitsänderungen berücksichtigen. VOX: 20-ms-Blöcke, RMS über 100 ms, −35 dBFS, adaptiver Abstand 10 dB, Hysterese 5 dB, Mindestdauer 200 ms. Alle Werte kalibrieren. Bewegung ODER Geräusch aktiviert beide Medien; 30 s Nachlauf ab letztem Ereignis; manueller Abruf mit 120-s-Lease. Kein Empfänger: lokale Erkennung bleibt aktiv. IR an unter 3 lx für 5 s, aus über 8 lx für 10 s; Hintergrund nach Umschaltung neu initialisieren, Audio bleibt aktiv. Sensorfehler melden; Rückfall über Kamerametadaten erst nach Prüfung.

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
