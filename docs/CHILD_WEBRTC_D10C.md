# D10c – echte Medien zum Android-Empfänger (Alpha 17)

Stand 13.12.2026. Implementierter erster isolierter Laborpfad, CI und Geräteprüfung offen. Nutzerentscheidung: kein lokaler Decoder auf dem Pi erforderlich. D10b.4a/.4b als Abnahme ersetzt, PR #72 geschlossen. Bestehende D10b.1–3 und synthetischer A3c Alpha 16 bleiben Regressionen.

## Architektur und Sicherheit

- Separater expliziter Sender test_android_real.sh --confirm-real-media, nur normaler Laborbenutzer, private direkte WLAN-Route, bestehende provisionierte mTLS-Zertifikate/Client-Pins; neue ALPN babycam-real-media-lab/1, keine automatische Ausweichwahl zum synthetischen Profil. Android eigene Schaltfläche D10c, Bestätigungsdialog und sichtbare Vorschau; FLAG_SECURE für das reale Fenster. Keine Speicherung, keine Medienmitschnitte, kein externes ICE, kein WSS-/IPC-v5-Produktpfad. Bestehende A3b/A3c-Modi unverändert.
- Nach TLS/Pin einmaliger rein lokaler SPS-Profiltest (eine AU im RAM, kein Versand; Kamera/Encoder wieder stoppen). Tatsächliche Baseline/Level 4.0–4.2 erforderlich; SDP über codec-preferences vor den ersten Medien erzeugen. Offer/Answer strikt auf tatsächliches Profil/Level und packetization-mode=1 prüfen; kein Herabstufen oder SDP-Fälschen. Android kann ggf. nur niedrigeres Level anbieten: dann fail closed, keine reale Übertragung. Native GStreamer-Verhandlung ohne vorherigen RTP-Buffer auf Pi noch offen.
- Android bestätigt nach CONNECTED anhand bestehender RTCStats-Prüfung DTLS und direktes Host-UDP-Paar mit beiden erwarteten WLAN-Adressen; separate READY-Nachricht auf mTLS-Kanal erst dann. Sender startet tatsächliche Kamera-/Mikrofonquellen erst nach READY; RTP-Pad-Gate geschlossen bis dahin. Sender bindet ICE an erwartete IPv4, prüft SDP und überwacht direkte WLAN-Route/Peer und Quellfortschritt. READY ist authentifizierte Empfängerbestätigung, kein unabhängiger senderseitiger ausgewählter-Paar-Nachweis. Native Bindungs-/Routen-/Negativabnahme weiterhin offen.
- H.264 bestehendes D9-Profil 1640×1232/25 FPS/3 Mbit/s, SPS/IDR-Prüfung, keine Neukodierung. Mono Opus 48 kHz/32 kbit/s, TOC-Frameanzahl/dauer prüfen: 960 Samples pro Paket, nominal 20 ms RTP-Schritt statt 13,5 ms anfänglichem Gst-Bufferintervall. PCM-Ursprung/ALSAring-Schätzung + Sampleindex, ursprünglicher Codec-PTS bleibt erhalten; gemeinsame monotone Sitzung, keine physisch validierte AV-Sync oder absolute Opus-Lookahead-Korrektur. Keine lokale Decodierung, nur Android decodiert.
- Begrenzte Übergabefreigabe/Generation und separate appsrc-Puffer wie D10b.3/.4a, keine leaky kodierten Daten, kein Warten auf freien Platz. Quellenfehler, Peer-/Routenfehler und Frist stoppen beide Pfade in diesem Laborprofil (kein R20-Produktverhalten). RTP-Gate sperrt neue Eingänge; bereits an native/Netzpuffer übergebene verschlüsselte Daten sind nicht rückholbar. Keine behauptete sofortige physische Rückholung. STOP/DONE nur nach bestätigtem Quell- und Pipeline-Cleanup; EOF oder fehlendes DONE ist Fehler. Keine EOS-Flush bei Abbruch. Äußerer Timeout begrenzt native Blockaden, keine Cleanup-Garantie bei SIGKILL.
- Vor Produktbetrieb tatsächliche IPC-/Peer-Freigaben, unabhängige senderseitige native Transportprüfung, WSS-Timing-Risiko, AV-Sync/Opus-Priming, Abbruch/Netzverlust/Hintergrund, Ressourcen und Mehrclients weiter abnehmen.

## Geräteprüfung

Erst nach erfolgreicher CI, Merge und erfolgreichem Android-Prerelease Alpha 17. Bestehende PKI bleibt; vorhandene Dienste auf dem Pi kontrolliert stoppen; Labor ohne Kind, Kamera auf Testobjekt, Mikrofon nur Testgeräusche. PC aktualisieren und child-client synchronisieren, APK aktualisieren. Aus child-client (PHONE_IP wie bisher setzen):

```bash
bash scripts/test_android_real.sh --confirm-real-media \
  "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP" \
  hw:CARD=adau7002,DEV=0
```

Normales Heim-WLAN, VPN aus, dieselbe provisionierte Serveradresse/Port wie A3c. Standard WLAN wlan0, Audio Kanal 0/Puffer 80 ms wie geprüfter Aufbau; falls abweichend zunächst Konfiguration prüfen. In der App Einstellungen → Diagnose → D10c – echte Kamera und Mikrofon (15 s, Labor), ausdrückliche Bestätigung und provisionierten Sender wählen. Kein synthetischer Modus gegen realen Sender und umgekehrt. Erst reguläres Ende testen: reales bewegtes Testobjekt sichtbar, Testgeräusch hörbar, bestätigtes direktes Host-Paar, ca. 25 fps/48000 Samples/s, nach Ende kein Standbild/Audio, Sender-Cleanup und runner exit=0. Danach separater manueller Abbruch im sichtbaren Livebetrieb und erneute Sitzung, jeweils Sender-Cleanup/DONE und Exit 0. Bei Fehler zuerst Pi-Log und App-Fehlerphase, keine Profil-/Puffer-/Sicherheitsgrenzen blind lockern. Kein Screenshot realer Bildinhalte; App-Diagnose nach Schließen beschreiben/abschreiben.

Native Peer-Verhandlung, tatsächliches SPS-Profil, Android-Decoder-Level, Timing und reale Datenübertragung noch nicht getestet. Kein Produktmonitoring. Referenz: https://gstreamer.freedesktop.org/documentation/webrtclib/gstwebrtc-transceiver.html .
