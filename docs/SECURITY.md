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

## Android-Laborverteilung (D16)

Kein INTERNET und keine Medienberechtigungen im Spike. Signierworkflow nur manuell auf main; eigener Labor-PKCS12-Schlüssel, Secrets statt Repository-Inhalt, APK-Signaturprüfung und SHA-256, keine Wiederverwendung des Labor-Schlüssels für Produktfreigabe ohne Review. Siehe [ANDROID_RELEASE.md](ANDROID_RELEASE.md). Kein echtes Pairing oder Medienzugriff implementiert.

## Netzwerk-Labor Alpha 2 (D19, vorgeschlagen)

[Netzwerkspezifikation](NETWORK_SECURITY_ALPHA2.md): TLS 1.3 mTLS mit eigener offline verwalteter Labor-CA, individuellen Leaf-Zertifikaten, PKIX-/Hostname-/EKU-Prüfung und beidseitiger SPKI-Allowlist. Kein 0-RTT, kein Trust-all, keine Klartextverbindung. Labor-PKI getrennt von APK-Signatur und produktiven Ed25519-Identitäten. Manuelle Provisionierung nur im Labor, kein Ersatz für QR-Pairing. Produkt-Transcript, Relay-Rendezvous und Sicherheitsreview weiterhin offen. Keine Implementierung oder Freigabe.

## Android-Laboridentität – Abschnitt 2

Siehe [ANDROID_LAB_IDENTITY.md](ANDROID_LAB_IDENTITY.md). Implementiert sind direktes Labor-PKI-Importprofil, explizite Peer-Pins, AES-GCM-Container (AndroidKeyStore), TLS-1.3-Kontext mit Peerprüfung im TrustManager und nach Handshake. Importierter privater Leaf-Schlüssel ist im Prozessspeicher nutzbar; kein Nachweis eines hardwaregebundenen Leaf-Schlüssels. Kein produktiver Ed25519-Schlüssel, kein WSS-Adapter, keine Netzfreigabe. T39/T44 bleiben offen bis Geräte- und Interop-Nachweis.

## Android-WSS-Labor – Abschnitt 3

[ANDROID_NETWORK.md](ANDROID_NETWORK.md): vor WebSocket-Upgrade vollständig authentifizierter TLS-1.3-Socket, fest provisionierte Pins/Identitäten, exakte Protokollwahl, lokales WLAN mit numerischer IPv4 und on-link-Prüfung, keine Proxy-/Mobilfunk-/VPN-Ausweichroute. Begrenzte Nachrichten/Warteschlangen und bestätigter Write/Flush, alte Generationen verwerfen. Server-403/Auth-/Versionsfehler blockieren; keine Produktfreigabe. T39–T44 Geräte-/Paketmitschnittprüfung offen.

Manuelle Labor-IP-Hinweise app-privat, Backup deaktiviert; Zuordnung an CA/Client/Server-Identität und SPKI-Pins. Kein Vertrauensnachweis durch gespeicherte IP, keine Änderung der mTLS-/Routingprüfungen; Löschung mit Laboridentität.

## Externer Relay (Implementierungsentwurf)

Statische individuelle Labortokens (nur SHA-256-Hashes auf Server) und gegenseitige Peer-Allowlist begrenzen Signaling; keine Produkt-Peer-Authentifizierung. TURN-REST-Credentials, Quoten und IP-Sperren; ergänzende Host-Firewall und DoS-Grenzen erforderlich. Signaling-Inhalte bleiben sichtbar, E2E-Signaturen/Replay-Schutz nicht umgesetzt. Keine Internetfreigabe vor Review. [Details](../server/README.md).

TURN-Integration: coturn 4.6.1 behandelt :: als Wildcard in IP-Bereichen; der bisherige IPv6-Sperrbereich blockierte auch IPv4. Nichtnull-Minima in 16 IPv6-Bereichen korrigieren dies, ohne die vorgesehenen Sperren aufzuheben. IPv6-Relay bleibt nicht unterstützt; IPv6-Allocation-Negativtest ergänzt. Host-Firewall und Prüfung aktueller Sicherheitsupdates bleiben Pflicht. Siehe [Testdokumentation](../server/tests/README.md).

### Historischer Freigabeblocker: coturn-Paketversion (4.6.1-2)

Vor dem Update verwendete die CI Debian Trixie coturn 4.6.1-2. Der [Debian Security Tracker](https://security-tracker.debian.org/tracker/source-package/coturn) führt diese Version mit offenen Schwachstellen, darunter [CVE-2026-27624](https://security-tracker.debian.org/tracker/CVE-2026-27624). Die IPv6-Sperrkorrektur ist kein allgemeiner CVE-Fix. Vor öffentlicher Freigabe gepflegte, gepatchte coturn-Version auswählen, Abhängigkeiten prüfen und die vollständige Integration erneut testen. Keine Produktivfreigabe dieses Images.

### Aktualisierung coturn 4.19.2 (03.12.2026)

Festgelegter Upstream-Commit ersetzt das veraltete Debian-Paket. Upstream enthält die Korrekturen zur IPv4-in-IPv6-Adressprüfung und lexikografischen IPv6-Bereichsprüfung; ein Nichtnull-IPv6-Sperrbereich ersetzt die 16 Altregeln. CLI, DTLS-Listener und Web-Admin explizit deaktiviert; keine neuen Ports, keine externen DB-Treiber. Siehe [Builddetails](../server/turn/README.md). Der konkrete Versionsblocker ist damit adressiert, vollständige Regression und Abhängigkeits-/CVE-Prüfung bleiben Voraussetzung zur Freigabe. Kein Nachweis genereller Schwachstellenfreiheit; keine Internetfreigabe.

Android-Labor-Discovery: DNS-SD nur auf eindeutigem zulässigem WLAN ab API 33, provisionierte ID/Port und on-link IPv4 prüfen, Mehrdeutigkeit ablehnen, unbekannte Fundstellen zählen. Nutzer übernimmt Adresshinweise ausdrücklich; keine Autorisierung oder Pin-Übernahme. Alte Resolve-Callbacks ignorieren. Diagnoseexport begrenzt und nur auf Nutzeraktion, keine Adressen/UUIDs/Schlüssel/Payload; Nutzer wählt Zielanbieter. Kein automatischer Upload. Paketmitschnitt/Android-Sicherheitsprüfung offen.

Debug-Verteilung: separater manueller main-Workflow mit geschützter Signing-Environment und separatem Debug-PKCS12. Build/Tests ohne Schlüssel, Signierjob ohne Gradle, expliziter Zertifikatsfingerprint, App-ID-/Versionsprüfung, keine Veröffentlichung bei Abweichung. Normale PR-CI nur mit temporären Testschlüsseln. [ANDROID_DEBUG_SIGNING.md](ANDROID_DEBUG_SIGNING.md).
