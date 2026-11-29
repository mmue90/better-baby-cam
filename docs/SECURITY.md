# Sicherheitskonzept -- Entwurf

R06/R07/R18/R19. Bedrohungen: fremde WLAN-Teilnehmer, manipuliertes mDNS/Signaling, Replay, gestohlene Geräte, kompromittierter Relay-Server, unberechtigte Konfigurationsänderungen und Dienstblockade.

-   Individuelle Ed25519-Identität; privater Schlüssel nur für berechtigten Dienst lesbar. Kein Standardpasswort. QR mit Geräte-ID, öffentlichem Schlüssel und zufälligem 128-Bit-Kopplungsgeheimnis; Provisionierung und QR-Erzeugung abstimmen.
-   Physischer Taster öffnet 120-s-Fenster. Authentifizierter TLS-Kanal mit Identitätsbindung vor Übermittlung von WLAN-Daten. Einmalige oder rotierbare Pairing-Geheimnisse als Ziel; Lebenszyklus noch festlegen. Rate-Limits und explizite Bestätigung.
-   Gegenseitige Authentifizierung über frische Nonces, signierten Sitzungskontext, Rollen, beide IDs und SDP einschließlich DTLS-Fingerprint. ICE-Kandidaten an authentifizierte Sitzung binden. Replay-Schutz, kanonische Serialisierung und Schlüsselrotation noch spezifizieren. Keine eigene Kryptoprimitive; Protokollreview erforderlich.
-   WebRTC DTLS-SRTP und SCTP über DTLS; TURN nur Paketweiterleitung. WSS schützt Transport zum Server, ersetzt nicht Peer-Authentifizierung. Kurzlebige TURN-Credentials, Quoten und Rate-Limits. Metadaten beim Relay minimieren.
-   Peer-Widerruf beendet aktive Sitzungen; Werksreset löscht Zulassungen und WLAN-Daten, Identitäts-/QR-Lebenszyklus klären. Keine Medienaufzeichnung, keine Geheimnisse oder SDP mit Zugangsdaten in Logs. Updates und Wiederherstellung sicher gestalten.
-   Keine unverschlüsselten Medienendpunkte; SSH im Produktbetrieb deaktivieren oder absichern. Dienstrechte minimieren. Lokaler Betrieb ohne Internet muss unabhängig bleiben.

Offen: konkrete Pairing-Protokollwahl, Zertifikatsbindung, Schlüsselablage auf SD ohne Hardware-Secure-Element, Update-Signaturen, Rollenmodell, externe Sicherheitsprüfung. Entwurf ist keine Sicherheitsfreigabe.
