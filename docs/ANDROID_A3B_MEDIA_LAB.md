# A3b – authentifizierter synthetischer Medienempfang

Stand 10.12.2026. Nur beaufsichtigter Laborversuch, nicht zur Überwachung eines Kindes. D10a ist auf main vorhanden; A3a auf Nutzergerät lokal erfolgreich. Dieses Profil ist getrennt von Alpha-2-WSS und dem späteren produktiven Protokoll. Kein echter Kamera-/Mikrofonzugriff, kein IPC, kein Pairing-Backend, kein Relay. Keine neuen Abhängigkeiten gegenüber den bereits inventarisierten GStreamer-/Python-/WebRTC-Komponenten.

## Ablauf

1. Separater einmaliger Sender `simulator/lab/webrtc_sender.py` auf Linux/Pi, vorhandene synthetische D10a-Pipeline (bewegter Ball 320×240/25 fps, H.264, Opus 440 Hz/48 kHz mono). Explizite IPv4-Bindung, erwartete Smartphone-IP, ein Client, maximal 60 s auf TCP-Verbindung warten. Kein Auto-Start/Service.
2. Direktes TLS 1.3 mit gegenseitiger PKIX-/SAN-/EKU-/SPKI-Prüfung aus der Labor-PKI, ALPN `babycam-media-lab/1` verpflichtend. Keine TLS-Session-Tickets serverseitig, kein Proxy, kein HTTP/WebSocket-Fallback. Server prüft Client-Pin vor Pipeline-Erzeugung, App prüft Server-Pin vor SDP. Reuse der bestehenden Laboridentität/Provisionierung und der gespeicherten IPv4-Adressen; keine neue Vertrauensentscheidung anhand SDP. SDP-Fingerprint durch den authentifizierten direkten TLS-Kanal an die beiden Teilnehmer gebunden; DTLS-Zertifikatsprüfung durch native WebRTC-Stacks. Kein Ersatz für produktives Ed25519-Pairing.
3. Begrenzte JSON-Zeilen (max. 64 KiB einschließlich LF), Reihenfolge Offer (Sender), Answer (App), Stop (App), Done (Sender nach NULL-Cleanup). Nur erwartete Felder, kein Trickling/ICE-Restart, keine Medien über TLS. Sender max. 30 s für Answer, 15 s für CONNECTED, 45 s für Stop; zusätzlich äußerer Linux-timeout. App 90 s Gesamtfrist mit Socket-Abbruch-Wächter, einzelne SDP/ICE-/Stats-Fristen und expliziter Abbruch; Native-API-Blockade kann trotzdem Cleanup verzögern.
4. SDP mit genau Audio und Video, verschlüsseltem RTP, SHA-256-Fingerprint, Richtung sendonly/recvonly, RTCP-mux, H.264/Opus und ausschließlich numerischen UDP-Host-Kandidaten für die jeweiligen TLS-IPv4-Adressen. GStreamer ICE auf die konfigurierte Adresse beschränken, ICE-TCP deaktivieren. Android native WiFi-Adapterfilter, kein STUN/TURN, keine IPv6-/TCP-Kandidaten akzeptieren. App prüft im laufenden Versuch dtlsState und ausgewähltes UDP-Host-Kandidatenpaar anhand RTCStats, lokale/entfernte Adresse müssen den TLS-Adressen entsprechen. Fehlende/abweichende Stats führen zum Abbruch. Java-Signaling-Socket ist WLAN-gebunden; native ICE-Sockets sind **nicht** durch die Java-SocketFactory gebunden. Adapterfilter, SDP- und Paarprüfung sowie regelmäßige Netzprüfung sind keine Garantie, dass nie ein anderer nativer Socket kurzzeitig benutzt wird. Deshalb nur isoliertes Test-WLAN, kein Mobilfunk/VPN/Ethernet/anderer Internetpfad, kein Internet-Uplink am Labor-AP. App verlangt eindeutiges WLAN als Default-Netz und prüft Routen-/Netzänderungen. Bei Netzwechsel, Verlassen der Einstellungsseite/Activity oder manuellem Abbruch Socket schließen und Peer auf Worker bereinigen. Keine echte Medienfreigabe.
5. Native VideoTrack-Sink zählt dekodierte Frames, behält keine Bilder. Aus RTCStats H.264 framesDecoded, Opus totalSamplesReceived und packetsReceived prüfen (Samples können auch Concealment umfassen, deshalb zusätzlich Pakete). Audiowiedergabe durch nativen Empfang; kein lokales AudioRecording, keine Aufnahmeberechtigung. Kein Live-Renderer/Vollbild in A3b. Nach Beginn beider Pfade 15 s messen: 20–30 Bilder/s sowohl Sink als auch Stats, 40.000–56.000 Audio-Samples/s und mindestens 35 Audio-RTP-Pakete/s. Kein vollständiger AV-Sync-/Qualitäts-/Hardwaredecoder-/Hörbarkeitsnachweis. Status nur als Laborergebnis, kein Gesundheits-/READY-Status, bisherige Überwachung separat und während A3b gestoppt. Erfolg nur bei bestätigtem Sender-Cleanup; bei Android-Cleanupfehler weitere native Tests bis Prozessneustart sperren. Keine automatische Wiederverbindung, keine Aufzeichnung.

## Einrichtung auf Pi oder Linux

Beaufsichtigtes separates Testnetz. Auf dem Pi bestehenden Babycam-Dienst entsprechend der bisherigen Laboranleitung stoppen; keine Änderung an Produktkonfiguration oder systemd. Checkout des A3b-Branches oder später main aktualisieren. Benötigt die bereits für D10a vorgesehenen nativen GStreamer-/GI-Pakete, zusätzlich die bereits im Simulator verwendete Python-Bibliothek cryptography (auf Pi Systempaket python3-cryptography; tatsächliche Version dokumentieren). Beispiel mit System-Python und Repo-Stamm als Arbeitsverzeichnis. IP-Adressen im Beispiel ersetzen. Keine Root-Ausführung und keine dauerhafte Firewallöffnung. Für WSL2 NAT nicht freigeben; Linux mit direkter LAN-Erreichbarkeit verwenden.

```bash
export PYTHONPATH="$PWD/simulator:$PWD/child-client/src"
# Neue, separate Labor-PKI außerhalb des Git-Verzeichnisses erzeugen.
python3 -m lab.pki --out "$HOME/babycam-a3b" --bind 192.168.1.50 --port 8443 --no-mdns
```

Starke Passwörter interaktiv, CA/privaten Serverkey nicht auf Smartphone kopieren. Nur client-1/client.p12, client-1/ca.pem, client-1/peers.json sicher übertragen und Fingerprints unabhängig abgleichen. Die App hat weiterhin nur eine Laboridentität: Import einer anderen PKI ersetzt die bisherige Identität. Vorher alte ursprüngliche Importdateien und deren Passwörter sowie Serveradressen sichern; danach bei Bedarf wieder importieren. Kein Kopieren desselben aktiven Serverkeys auf mehrere Geräte. Alternativ eine bereits exklusiv für diesen Pi provisionierte Laboridentität verwenden; Port muss zur Manifest-Provisionierung passen. Kein gewöhnlicher Simulator am gleichen Port.

Smartphone: Flugmodus an, WLAN wieder einschalten, VPN aus, mit isoliertem Labor-AP verbinden. IPv4 des Smartphones ermitteln, im Beispiel 192.168.1.60. Für mTLS und ICE direkte Erreichbarkeit beider Geräte im selben lokalen Netz, keine Client-Isolation.

```bash
timeout --kill-after=5s 160s python3 -m lab.webrtc_sender \
  --config "$HOME/babycam-a3b/server-1/config.json" \
  --client-address 192.168.1.60
```

Sender wartet einmalig; für jeden Versuch neu ausführen. App: Einstellungen → Labor-Zertifikate verwalten, Identität importieren, WSS-Server/Adressen → IP des Pi eingeben und **Speichern**, nicht Starten. Einstellungen → Diagnose → **A3b – synthetischer Medienempfang (15 s)**, provisionierten Server wählen. Lautstärke vorab angemessen einstellen; App während Test sichtbar lassen. Fortschritt und Ergebnis als Text; keine Bilddarstellung. Erwartetes Resultat (nur Beispiel): ca. 25 Bilder/s und 48.000 Audiosamples/s, direktes Host-ICE-Paar bestätigt; Testton hörbar separat prüfen. Server meldet Cleanup. Bei Fehler Screenshot der redigierten Phase/Fehlerklasse und feste Sender-Phasenmeldung erfassen; keine SDP/ICE/Keys. Bei fehlendem GStreamer-Plugin, striktem SDP-Profil oder ungeklärtem Netzwerkbefund nicht auf unsichere Konfiguration ausweichen.

## Prüfung und Grenzen

- JVM: Signaling-Framing/SDP, falsche Route/Richtung, doppelte/unbekannte Nachricht, RTCStats-Paar/DTLS/Codec, ALPN passende/fehlende Profile; bestehende TLS-/WSS-Tests. Python: Profil-Positiv/Negativtests, native CI mit Wegwerf-PKI und zwei GStreamer-Peers auf demselben Linux-Host; kein Android-/WLAN-Nachweis.
- Gerät: positiver Test zweimal; falscher Serverpin, falscher ALPN/normaler WSS-Server, fremde Clientadresse und fremder Clientpin, Netzwechsel, Abbruch, abgelaufene Zertifikate, fehlende Berechtigung und keine konkurrierende Überwachung. Paketmitschnitt im Testnetz: ausschließlich genehmigte lokale Endpunkte, TLS/DTLS-SRTP, kein Klartext-RTP; zusätzliche native Routingprüfung erforderlich. Keine realen Medien im Test. Ton, Ressourcen und Temperatur prüfen. WSS-Regression danach.
- Sender-Zulassung statisch pro einmaligem Aufruf; laufender Widerruf durch Stop/Prozessende, keine produktive Revocation-Schnittstelle. EOF/Timeout beendet synthetische Sitzung; native Blockaden/OS-Prozesskill bleiben Grenzen. R20/R21 und produktive Autorisierung bleiben offen; A3c Renderer/Medienfrische/DEGRADED-Regel, A3d echte Quellen und Mehr-Empfänger.
- Version 0.1.0-alpha.4 / VersionCode 4 vorbereitet. Bestehende Signatur/App-ID und manueller Release-Prozess unverändert. Kein Release oder Merge in diesem Aufgabenbranch.

Referenzen: https://gstreamer.freedesktop.org/documentation/webrtclib/gstwebrtcice.html ; https://www.w3.org/TR/webrtc-stats/ ; https://webrtc.googlesource.com/src/+/refs/heads/main/sdk/android/api/org/webrtc/PeerConnectionFactory.java .


### Gemeinsamer Pi–Android-Gerätetest (10.12.2026)

Nutzerentscheidung: weitere Untersuchung des lokalen GStreamer-Empfängers auf dem Raspberry Pi einstellen; stattdessen Android als realen Empfänger verwenden. D10a lokaler Pi-Test fehlgeschlagen, PR #47 Korrekturhypothese und CI erfolgreich, aber keine erneute Pi-Bestätigung und keine Merge-Anforderung. D10a-Sender wird aus main unverändert für A3b verwendet. Keine Sicherheits- oder Medienfreigabe daraus ableiten. A3b bereits in veröffentlichter Alpha 5 enthalten; keine neue APK/Version für diesen Test erforderlich.

Runner `child-client/scripts/test_android_a3b.sh` (check/run), bestehende /opt/babycam/venv, explizite Labor-PKI und Smartphone-IPv4, optional WLAN-Interface (Standard wlan0). Prüft lokale private IPv4, direkte Route über WLAN mit zur PKI passender Quell-IP, TLS-Konfiguration (kein Handshake), Sender-Plugin-Verfügbarkeit und Herkunft/Hash der zwei Module; keine Prüfung des gesamten Netzes oder der Android-Routen im Voraus. Führt den bestehenden einmaligen A3b-Sender unverändert aus. Kein root, keine automatische Installation/PKI-Erzeugung, keine Änderung an Konfiguration oder Firewall, keine Aufzeichnung. Log im Benutzer-Home babycam-A3b.*.log; Exitcode des Senders bleibt erhalten. Vorher isoliertes WLAN ohne Uplink, Mobilfunk/VPN aus, andere Babycam-/WSS-Prozesse stoppen, vorhandene ausschließlich diesem Pi zugeordnete PKI bevorzugen. Wenn neue PKI erforderlich, nur client-1/client.p12, ca.pem, peers.json auf das Telefon übertragen; vorhandene Original-Importdateien/Passwort/Adressen sichern, Import ersetzt bestehende App-Identität. Kein Server-/CA-Privatkey kopieren.

Ablauf: vom Repo-Stamm `bash child-client/scripts/test_android_a3b.sh check "$HOME/babycam-a3b/server-1/config.json" SMARTPHONE_IP`, danach denselben Aufruf mit run. In App Einstellungen → Labor-Zertifikate verwalten, ggf. Import; WSS-Server / Adressen → Pi-Adresse speichern; Überwachung gestoppt lassen; Diagnose → A3b – synthetischer Medienempfang (15 s) → provisionierten Sender wählen, innerhalb 60 s ab Sender-Warteanzeige starten. App im Vordergrund lassen. Ergebnis-Screenshot und Runner-Log nach Test bereitstellen, keine Schlüssel/SDP. Zwei erfolgreiche Versuche empfohlen, Fehlerfälle anschließend gezielt; A3b zeigt noch kein Livebild, prüft Dekodierung/Stats und direktes ICE-Paar. Tatsächliche Hörbarkeit separat. D10b echte Encoderdaten und A3c Renderer erst nach Geräteverbindung, keine Produktfreigabe. Runner ist neu und auf Zielhardware noch nicht getestet.


### Synchronisierter Kinderclient ohne Git-Checkout

Nutzerworkflow: Repository auf PC aktualisieren, ausschließlich child-client auf Pi synchronisieren. Der A3b-Runner löst den Pfad relativ zu seinem eigenen Ordner auf, benötigt weder Git noch simulator/ auf dem Pi und verwendet die kopierten, unveränderten Labormodule unter scripts/a3b_support/lab. Diese sind ein temporärer bytegleicher Spiegel der fünf Simulator-Labormodule (__init__, protocol, security, pki, webrtc_sender); Paritätstest im vollständigen Repo, keine getrennte Weiterentwicklung. Simulator bleibt maßgebliche Quelle; Änderungen an diesen Dateien müssen den Spiegel aktualisieren. Ruff-Ausnahme ausschließlich für den unverändert gespiegelten Unterordner, bestehende Prüfungen sonst unverändert. Kein Eingriff in Produktmodule oder Zertifikate. Aus dem synchronisierten child-client-Ordner:

```bash
# Falls neue exklusive Labor-PKI erforderlich (Adresse anpassen):
PYTHONPATH="$PWD/scripts/a3b_support:$PWD/src" /opt/babycam/venv/bin/python -m lab.pki --out "$HOME/babycam-a3b" --bind "$PI_IP" --port 8443 --no-mdns
# Vorprüfung / Sender:
bash scripts/test_android_a3b.sh check "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP"
bash scripts/test_android_a3b.sh run "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP"
```

Kein git/pip auf Pi nötig. Log enthält Modulhashes und optional Git-Revision nur bei vollständigem Checkout. Bestehende Labor-PKI bevorzugen, wenn exklusiv für Pi provisioniert. Nur isoliertes WLAN und synthetischer Test; keine Produktfreigabe.

10.12.2026 – Gerätebefund A3b: Nutzer bestätigt GrapheneOS-Netzwerkberechtigung war ausgeschaltet; nach Freigabe WIFI_SELECTION überwunden. Pi-Log babycam-A3b.l4mHN73L.log: Python 3.13.5, cryptography 43.0.0, GStreamer 1.26.2, Vorprüfung OK, TCP-Warteanzeige, LabError, Exit 1. Android meldet mTLS (SSLHandshakeException). Kein bestätigter Handshake oder Medienempfang. Plausible Ursache: tatsächliche Smartphone-IP weicht vom Startparameter ab (Ablehnung vor TLS); alternative Ursachen ALPN oder andere Fehler noch offen. Sender und bytegleicher Spiegel erhalten feste Phasen-/TLS-Diagnose, keine Adressen, Schlüssel, SDP oder Rohfehler. Keine Änderung der Zulassung oder Zertifikate. Normales Heim-WLAN gemäß Nutzerentscheidung; kein isoliertes WLAN erforderlich. Aktuelle Smartphone-IPv4 prüfen, Runner mit check/run aus child-client verwenden. Kein App-Update für diese Senderdiagnose erforderlich. Erneute Geräteprüfung offen.
