# Sicherheitskonzept -- Entwurf

R06/R07/R18/R19. Bedrohungen: fremde WLAN-Teilnehmer, manipuliertes mDNS/Signaling, Replay, gestohlene Geräte, kompromittierter Relay-Server, unberechtigte Konfigurationsänderungen und Dienstblockade.

-   Individuelle Ed25519-Identität; privater Schlüssel nur für berechtigten Dienst lesbar. Kein Standardpasswort. QR mit Geräte-ID, öffentlichem Schlüssel und zufälligem 128-Bit-Kopplungsgeheimnis; Provisionierung und QR-Erzeugung abstimmen.
-   Physischer Taster öffnet 120-s-Fenster. Authentifizierter TLS-Kanal mit Identitätsbindung vor Übermittlung von WLAN-Daten. Einmalige oder rotierbare Pairing-Geheimnisse als Ziel; Lebenszyklus noch festlegen. Rate-Limits und explizite Bestätigung.
-   Gegenseitige Authentifizierung über frische Nonces, signierten Sitzungskontext, Rollen, beide IDs und SDP einschließlich DTLS-Fingerprint. ICE-Kandidaten an authentifizierte Sitzung binden. Replay-Schutz, kanonische Serialisierung und Schlüsselrotation noch spezifizieren. Keine eigene Kryptoprimitive; Protokollreview erforderlich.
-   WebRTC DTLS-SRTP und SCTP über DTLS; TURN nur Paketweiterleitung. WSS schützt Transport zum Server, ersetzt nicht Peer-Authentifizierung. Kurzlebige TURN-Credentials, Quoten und Rate-Limits. Metadaten beim Relay minimieren.
-   Peer-Widerruf beendet aktive Sitzungen; Werksreset löscht Zulassungen und WLAN-Daten, Identitäts-/QR-Lebenszyklus klären. Keine Medienaufzeichnung, keine Geheimnisse oder SDP mit Zugangsdaten in Logs. Updates und Wiederherstellung sicher gestalten.
-   Keine unverschlüsselten Medienendpunkte; SSH im Produktbetrieb deaktivieren oder absichern. Dienstrechte minimieren. Lokaler Betrieb ohne Internet muss unabhängig bleiben.

Offen: konkrete Pairing-Protokollwahl, Zertifikatsbindung, Schlüsselablage auf SD ohne Hardware-Secure-Element, Update-Signaturen, Rollenmodell, externe Sicherheitsprüfung. Entwurf ist keine Sicherheitsfreigabe.

## Android (D14, vorgeschlagen)

Ed25519-Kompatibilität bewahren; Keystore-Ed25519 nur bei nachgewiesener Unterstützung, sonst etablierte Bibliothek mit AES-GCM-verschlüsselter Identität und Keystore-Schlüssel als Review-Kandidat. Kein Trust-all TLS, keine Backups sensitiver Daten, keine Logs von QR/SDP/Medien. Lokale Netzwerk- und ICE-Routen kontrollieren. Details und Risiken in [Android-Konzept](ANDROID_CLIENT.md), Tests T24–T26/T31. Keine Sicherheitsfreigabe.

## Lokale IPC-Laborintegration (03.12.2026)

Unix-Socket in privatem Verzeichnis, Modus 0600, beidseitige Linux-SO_PEERCRED-Prüfung auf dieselbe UID, ein Client, striktes längenbegrenztes Nachrichtenformat, keine automatische Entfernung vorhandener Pfade. Erneuerbare 3-s-Laborfreigabe, bei EOF/Protokollfehler/Timeout widerrufen, nach Reconnect zunächst OFF-Abgleich. Keine Übertragung von Rohmedien, keine Peer-Autorisierung simuliert. Kein Schutz vor anderen Prozessen gleicher UID oder root; getrennte Dienstkonten, unabhängiger Watchdog und atomare fail-closed Netzfreigabe vor Produktbetrieb offen. Details: [CHILD_IPC.md](CHILD_IPC.md).

AV-Labor 04.12.2026: explizite IPC-Version 2, kein Fallback auf Kamera-only bei Audiofehler, Medienfreigabe nur bei frischem Audio- und Kamerastatus. Bisherige lokale UID-/Socket-/Lease-Prüfung bleibt bestehen. Kein PCM über IPC, keine Aufzeichnung, keine simulierte Peer-Autorisierung. Watchdog und produktive Medienfreigabe offen.

R20 (04.12.2026): Die bisherige gemeinsame AV-v2-Abschaltung ist historischer Laborstand. Ziel ist Erhalt des gesunden Medienpfads bei isoliertem Medienfehler, nicht Erhalt einer ungültigen Sicherheitsfreigabe. Bei Authentifizierungs-, Autorisierungs-, IPC-Lease- oder gemeinsamem sicherheitskritischem Fehler keine unberechtigte Übertragung beider Medien. Teilausfall und Übertragungszustände getrennt melden, keine Aufzeichnung und keine falsche READY-Anzeige. Siehe CHILD_MEDIA_RESILIENCE.md; Umsetzung offen.
