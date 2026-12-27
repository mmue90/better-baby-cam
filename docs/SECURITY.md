# Sicherheitskonzept -- Entwurf

### I4.6.9 – Laufzeitprüfung

Die monotone Prüfzeit folgt dem Dateilesen. Zukunftszeit, Ablauf und
abweichende Ereignisse werden weiterhin abgewiesen. Kein Rückgriff auf
alte Nachweise. Der Nachlauf bewahrt lediglich den lokalen Bedarf. Ein
fehlender Steuerungsnachweis sperrt den Transport auch im Nachlauf.
Zusätzlicher PCM-Speicher im RAM verlängert keine Medienberechtigung.

## I4.6 – abgestimmtes Laborprofil vom 21.12.2026

Transport und befristete Freigabe sind getrennt. Nur konfigurierte
mTLS-Peers im direkten WLAN. Ein gültiger Steuerungsnachweis ohne Ereignis
gestattet ausschließlich Verbindungsbereitschaft. Für Nutzdaten müssen
Empfänger, Steuerungssitzung, Ereignis, bestätigtes Fenster, IPC-Generation,
Spur und Zeitgrenzen zusammenpassen. Das native Gate prüft PTS-Einträge
vor webrtcbin, auch bei Pufferlisten. Beim Schließen werden die Einträge
gelöscht. Sperren wirken ab Prüfung, bereits weitergereichte Pakete können
noch unterwegs sein. NACK am Sender deaktivieren, falls unterstützt.
Reste im Netz und Empfängerpuffer gesondert messen. Android verdeckt die
Vorschau und schaltet stumm. Bei Widerruf des Steuerungsnachweises wird
der betreffende Transport beendet. Keine Freigabe für Produktbetrieb.
[Negativtests](I46_TESTPLAN.md) einschließlich Sitzungswechsel sind offen.

### I4.5 – ausdrücklich aktivierter Medienversuch

Das native Ereignis-Gate beschränkt die IPC-Frist zusätzlich auf den
Empfängernachweis. Widerruf schließt das Gate synchron. Erst nach
Worker-Ende, Pipeline-Abbau und Freigabe beider RTP-Probes darf ein neuer
Versuch mit geleerten Token- und PTS-Tabellen beginnen. Kein automatischer
Rückfall auf das Python-Gate. Trace nur im Labor, ohne SDP oder Nutzdaten.

In webrtc hat der Media-Dienst zusätzliche Rechte für AF_INET, lesenden Zugriff
auf Status und Sitzungsnachweis und eigene systemd-Kopien der Labor-Credentials.
Der Zugriff vergrößert die Vertrauensgrenze auf Media. Kein Schlüssel im Core-
oder Android-Status. Die Berechtigung erfordert genau eine bewusst konfigurierte
Client-ID, die zugehörige Pinprüfung, Telefon-IP, direkte WLAN-Route, eigene
ALPN, die aktuelle Control-Sitzung und das Ereignis. Ein Neustart des Geräts
entfernt die Laufzeitkonfiguration. Ein Dienstneustart allein widerruft die
konfigurierte Laborberechtigung nicht. Widerruf durch Rückbau auf locked.
Bei Identitätswechsel müssen auch die Credential-Kopien neu geladen werden.

Das ist kein universelles Pairing und kein Nachweis der Produktsicherheit.
Eine bereits ausgelieferte Nachricht kann nicht zurückgerufen werden.
Kein automatischer Start der Vorschau im Hintergrund. Negative Prüfungen
und Freigabegrenzen stehen im [Prüfplan](I45_TESTPLAN.md).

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

## Lokale IPC-Laborintegration (03.12.2026)

Unix-Socket in privatem Verzeichnis, Modus 0600, beidseitige Linux-SO_PEERCRED-Prüfung auf dieselbe UID, ein Client, striktes längenbegrenztes Nachrichtenformat, keine automatische Entfernung vorhandener Pfade. Erneuerbare 3-s-Laborfreigabe, bei EOF/Protokollfehler/Timeout widerrufen, nach Reconnect zunächst OFF-Abgleich. Keine Übertragung von Rohmedien, keine Peer-Autorisierung simuliert. Kein Schutz vor anderen Prozessen gleicher UID oder root; getrennte Dienstkonten, unabhängiger Watchdog und atomare fail-closed Netzfreigabe vor Produktbetrieb offen. Details: [CHILD_IPC.md](CHILD_IPC.md).

AV-Labor 04.12.2026: explizite IPC-Version 2, kein Fallback auf Kamera-only bei Audiofehler, Medienfreigabe nur bei frischem Audio- und Kamerastatus. Bisherige lokale UID-/Socket-/Lease-Prüfung bleibt bestehen. Kein PCM über IPC, keine Aufzeichnung, keine simulierte Peer-Autorisierung. Watchdog und produktive Medienfreigabe offen.

R20 (04.12.2026): Die bisherige gemeinsame AV-v2-Abschaltung ist historischer Laborstand. Ziel ist Erhalt des gesunden Medienpfads bei isoliertem Medienfehler, nicht Erhalt einer ungültigen Sicherheitsfreigabe. Bei Authentifizierungs-, Autorisierungs-, IPC-Lease- oder gemeinsamem sicherheitskritischem Fehler keine unberechtigte Übertragung beider Medien. Teilausfall und Übertragungszustände getrennt melden, keine Aufzeichnung und keine falsche READY-Anzeige. Siehe CHILD_MEDIA_RESILIENCE.md; Umsetzung offen.

R20-Stufe 1: lokale Fehlerisolation ohne IPC/Netzwerk in Hardware-Kurztests A–D erprobt. Die Autorisierung und die getrennten IPC-v3-Freigaben sind weiterhin offen; keine Sicherheitsfreigabe.

IPC v3 (04.12.2026): unveränderte lokale UID-/Socket-/Framing-Prüfungen, striktes v3-Schema, erste Anfrage beide false, 3-s-Lease und Status-/Pfadfrische, neue Video-Epoch erst nach OFF-Quittierung. Kein Rückfall auf lokale Medienfreigabe bei IPC-Verlust; Teilausfall hebt Autorisierungsgrenzen nicht auf. Kein Netzwerk-/Produkt-Peer-Nachweis; gemeinsame Prozessfehler und physische Stoppzeit bleiben Grenzen. Details CHILD_IPC_V3.md. Hardwaretest offen.

IPC-v3-Hardwareteilprüfung 04.12.2026: Bei Audiofehler bleibt Video unter bestehender Lease aktiv; nach beobachtetem IPC-Disconnect beide Freigaben false, Encoder OFF nach 461 ms, Kameraanalyse weiter; Reconnect mit neuer Epoch und neuem Encoderzyklus. Exakte Signalzeiten fehlen, daher keine verifizierte 3-s-Gesamtabschaltgrenze. Bei Totalausfall beide Freigaben false, Statusdienst weiterhin verbunden. Keine Netzwerk-/Autorisierungsabnahme. CHILD_IPC_V3.md.

IPC-v4-Recovery-Labor: neue Mediengeneration widerruft nur deren Freigabe; gültige gemeinsame Lease, individuelle Frische und neue generationstreue Anfrage erforderlich. Video-OFF-Quittierung pro Epoch/Generation. Kein autonomes Streaming bei IPC-Verlust. Kein Hardware-Reopen ohne Worker-Ende und Cleanup-Nachweis. BLOCKED bei unklarem Cleanup, keine erzwungene parallele Hardwareöffnung. Same-UID-Labor, keine Peer-Autorisierung, native Blockaden/Prozessabsturz bleiben gemeinsame Fehlerdomäne. CHILD_RECOVERY.md.

Medien-Diagnose 05.12.2026: nur explizites Recovery-Labor, numerische Status-/Ressourcendaten, keine Medieninhalte oder neue IPC-/Netzfreigabe. Startvergleich nur initial, keine Freigabe vor gültigem Core-Abgleich. Cleanup-Bestätigung vor erneutem Start im Serienrunner. Keine automatische thermische Schutzfunktion. CHILD_MEDIA_DIAGNOSTICS.md.

D8c.1 (06.12.2026): IPC-v5-Schema mit sechs Komponenten, Statushistorie, epoch-/quell-/encodergebundener einmaliger Freigabe und expliziter OFF-Quittierung; Core-Entscheidung mit Analyse-/Encoder-/Quell-Fallback und Nachlauf. Vorhandener Unix-Socket-Server um expliziten v5-Dispatch erweitert, v1–v4 unverändert. CHILD_IPC_V5.md beschreibt Vertrag und notwendige D8c.2-Laufzeitadapter. Simulierte Status-/Socket-Tests; CI-Nachweis im PR #34. Keine CLI-/Hardwareintegration, Opus oder Netzfreigabe. D8c.2 offen.

D8c.2 (06.12.2026): gemeinsame v5-Laborlaufzeit mit dynamischem Start, echten Fortschrittszeitpunkten, reservierten H.264-Token, expliziter Core-/Media-CLI --lab-ipc-v5, Reconnect/Lease und Cleanup. Zehn Integrationstests; CI-Nachweis im PR #34. Opus UNAVAILABLE, DEGRADED/FALLBACK und Core Exit 1 erwartet; H.264 nur lokal verworfen. Zielhardwareprüfung offen; D8d folgt nach Smoke-Test. Keine Änderung von IPC-v4-Modus, Konfiguration oder Produktfreigabe. Details CHILD_IPC_V5.md.

## R21 – Mehrere Elternclients (07.12.2026; Entwurf)

Jeden Elternclient separat koppeln und autorisieren. Individuelle Identitäten, Sitzungsbindung, DTLS-Fingerprint-Prüfung, Schlüssel und Replay-Schutz je Peer; keine gemeinsamen privaten Schlüssel oder unverschlüsselte Medienweiterleitung. Entzug einer Peer-Zulassung beendet dessen Sitzungen und Medienfreigaben, nicht die des anderen berechtigten Peers. Ressourcenlimits, Missbrauchsschutz, parallele Konfigurationsbefehle und sichere Wiederverbindung prüfen. Keine Sicherheitsfreigabe.

## R22/R23 – Konfigurationssicherheit (Grundkonzept beschlossen; Review offen)

Nur explizit berechtigte Peers ändern erlaubte Parameter. Revisionsprüfung und atomare Übernahme; keine Geheimnisse in Status, Logs oder Antworten. Physisches Setup-Fenster allein ist keine Authentifizierung. BLE Just Works allein schützt nicht vor MITM; etablierte authentifizierte Sitzung mit gebundener Geräteidentität und sicherem Erstkopplungsnachweis erforderlich. Rate-/Größenlimits, Ablauf, Widerruf, keine Hintergrund-Werbung außerhalb des Fensters. Kein externes Connectivity-Probing in LOCAL_ONLY ohne ausdrückliche Zustimmung; lokale Überwachung nicht von Internetstatus abhängig machen. R24-Portalbrowser/Proxy nicht im aktuellen Umfang; Sicherheitsanforderungen dafür im zurückgestellten Konzept CONFIGURATION_PROVISIONING.md aufbewahrt. Kein Sicherheitsreview oder Freigabe bestätigt.

## Android-UI – APP-R08/APP-R09 (07.12.2026)

Sperrbildschirmvorschau ist ein plattformabhängiges Ziel; Datenschutz, System-Sichtbarkeit und Text-Fallback prüfen. Explizite Freigabe sensibler Bilder und flüchtige Vorschauen sind Umsetzungsvorschläge. R18 bleibt verbindlich; spätere optionale Videoaufnahmen mit gemeinsamer Ereignis-Aufbewahrungsdauer erfordern vor Implementierung ein Speicherschutz-, Backup- und Löschkonzept. Keine Medien in Logs oder Repository. Siehe [APP_REQUIREMENTS.md](APP_REQUIREMENTS.md). Keine Sicherheitsfreigabe.

D8d (07.12.2026): lokale GStreamer-Opus-Kodierung im IPC-v5-Labor, eigene PCM-Queue und Encoder-/Recovery-Token, separate Codec-Worker, keine Medienaufzeichnung/Netzausgabe. Initialer Warmup ohne künstlichen Recovery-Hold. Softwaretests mit Codec-Double; CI-Nachweis im PR #34. Native Python-GStreamer-/Zielhardwareprüfung und D8e offen. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d.2-Nacharbeit (07.12.2026): Opus-vor-H.264-Core-Freigabestaffelung, expliziter STOPPING-Status, begrenzte IDLE-Stopptransaktion ohne künstlichen Recovery-Hold, echte Fortschrittszeitpunkte nach nativen Operationen, PTS-/Start-/Stoppdiagnosen. Sechs neue Regressionstests; CI-Nachweis im PR #34. Frische-/PTS-/Lease-Grenzen unverändert; echte Fehler weiterhin sichtbar, keine neue Freigabe ohne sichere OFF-Quittierung. Zielhardwarewiederholung offen; v5 Media/Core gemeinsam aktualisieren. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d.2 (07.12.2026, Nutzerentscheidung): H.264 vor Opus bei gemeinsamem Start, danach einmalige GStreamer-Vorinitialisierung (GI/init_check/Plugin-Laden, keine Pipeline oder PCM). Video bei Vorbereitung/Fehler weiterhin verfügbar, keine neue Freigabe bei unbestätigter Vorbereitung. Separates Vorbereitungsbudget 5 s, alle bisherigen Encoder-/Frische-/Lease-/Puffergrenzen unverändert. Softwaretests und Hardwarevergleich, Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8e.3 (07.12.2026): Nutzer stellt Erststartoptimierung zurück; D8e.1 bleibt teilweise bestanden. Einmalige gezielte Health-Fehler für sechs Komponenten und Vorbereitungs-Exception im expliziten zeitbegrenzten v5-Labor implementiert. Zehn neue Softwaretestfälle, CI noch zu bestätigen. Separater Runner test_D8e_3.sh r1, Bash/Python-Syntax geprüft, Hardware offen. PTS-/Frische-/Lease-/Recovery- und Startparameter unverändert; Details CHILD_MEDIA_D8.md. Keine Produktfreigabe.

Android UI/WebRTC A3a: ausschließlich lokal erzeugtes receive-only SDP-Angebot, keine Weitergabe von SDP/Kandidaten, keine Aufnahmeberechtigungen, kein Local-/RemoteDescription-Aufruf, kein Medien-/Signaling-Verkehr vorgesehen; tatsächliche native Netzaktivität/ABI am Gerät prüfen. Separates flüchtiges Ereignisjournal, Textbenachrichtigungen privat, keine Aufnahmen/Sperrbildschirmbilder. Produkt-Pairing, authentifiziertes D10a-Signaling, native ICE-Routenbindung, R20/R21 und Sicherheitsreview bleiben offen; bestehende mTLS-/Alarmgrenzen unverändert. [ANDROID_WEBRTC_LAB.md](ANDROID_WEBRTC_LAB.md).

A3b-Labor 10.12.2026: bestehende TLS-1.3-PKI/Peer-Pins, separates obligatorisches ALPN babycam-media-lab/1, SDP über direkte authentifizierte Sitzung, nur verschlüsselte sendonly/recvonly-Medien und UDP-Hostkandidaten an TLS-Adressen, GStreamer lokale ICE-Adresse, Android Adapterfilter/ausgewähltes Paar/Netzprüfung. Native ICE-Routenbindung nicht garantiert, ausschließlich isoliertes WLAN und synthetische Quellen; keine echte Medienfreigabe. Statische Clientzulassung, begrenzte Einmalsitzung, EOF/Stop/Fristen, keine Speicherung. [Schnittstelle](ANDROID_A3B_MEDIA_LAB.md).

Android Alpha 5: bei Update bestehende Laboridentität im V1-AES-GCM-Container/AndroidKeyStore unverändert lesen und vollständig revalidieren. Keine Backup-Freigabe, Klartextkopie, automatische Neuprovisionierung oder Rotation bei Ladefehler. Redigierte Diagnose, explizite Benutzeraktion für Import/Löschung, nicht geheime boolesche Bestandsmarkierung ohne Vertrauenswirkung. Update-Regression nur mit temporärer CI-PKI; tatsächlicher Gerätebefund offen. [ANDROID_LAB_IDENTITY.md](ANDROID_LAB_IDENTITY.md).


### D10c – Runtime-RTP-Freigabe (Implementierung im Aufgabenbranch)

Zusätzliche PTS-Metadatentabelle (128 je Kanal), erneute IPC-Epoch-/Generations-/Sitzungs-/Frischeprüfung am letzten RTP-Pad vor webrtcbin. Vorlauf PTS=0 bleibt gesperrt. Widerruf vor NULL-Cleanup; bereits nach dem Pad angenommene Daten nicht rückholbar. Lokaler Test nutzt ausschließlich Loopback-Kandidaten, keinen Signaling-Listener oder Relay; fest eingebauter Testempfänger ohne Dekoder. Keine externe Peer-Authentifizierung oder Produktfreigabe. Native Loopback-Bindung und PTS-Verhalten müssen geprüft werden; keine Ausweichroute bei Fehler. D10c-Labor-mTLS und Android-Profil unverändert. Kein neuer Kryptoprimitiv oder Medienlogging.


### D10c – authentifizierter Android-Runtime-Labortest (15.12.2026)

Bestehende TLS-1.3/mTLS-/Client-Pin-/ALPN-/direkte WLAN-/SDP-/ICE-/DTLS-Prüfungen vor Live-Medien unverändert. Kein Hardwarestart vor erfolgreicher Authentifizierung im neuen Runner, kein externer IPC-Zugriff. Genau ein Accept, Listener danach geschlossen, keine Wiederaufnahme/Relay/Fallback. READY muss Profil entsprechen, lokale Prime-Daten nie senden, neue Live-Sitzung an beide konkrete IPC-Epoch/Generationen binden. Runtime-Lease 5 s nur durch authentifiziertes Alive erneuern, absolute Frist auch am RTP-Gate, aktuelles Token/Frische pro RTP-Gruppe. STOP/EOF/Verlust/Fehler widerrufen vor Cleanup; DONE erst nach bestätigtem Cleanup und Core Exit 0. Vorläufiger Einmal-Labortest mit zwei geforderten Medienpfaden, kein Produkt-R20-Verhalten; native Sicherheits-/Routen-/Zeit- und Negativtests offen. Kein Einsatz am Kind, keine Aufzeichnung, keine neue APK/PKI/Wire-Version.

### D10c – Transportthreads (15.12.2026)

Getrennte appsrc-Worker ändern keine Autorisierungs-/Frische-/Lease-/IPC-/RTP-Grenzen. Start nur nach bestehendem READY/activate, je Track ein Schreiber, Mischbetrieb mit Pump gesperrt. Worker-Ausnahme schließt Gate, kontrollierter Sitzungsabbruch; beim Cleanup endgültiger Gate-Widerruf und lokale Sitzung beenden vor Worker-Join. Bei ausstehendem nativen Push nach gemeinsam 2 s kein paralleles Peer-NULL, keine bestätigte Freigabe und kein DONE. Bereits hinter Gate angenommene Daten nicht rückholbar. Tests mit Doubles, native Wirkung/Timing offen. Keine Produktfreigabe.

### D10c – Producer-Weckung (15.12.2026)

Condition-Weckung ist keine Autorisierung. take/current/current_group und RealRtpGate/RtpAuthorization prüfen unverändert Sitzung, IPC-Generation, Lease und Medienalter. Queue-Prädikat/Notify atomar unter gemeinsamem Queue-Lock, keine native Operation unter diesem Schloss. Stop/Ende/erkanntes Leaseende wecken beide Waiter, alte Sitzung kann keine neue Queue beanspruchen. 100-ms-Leerlauf-Fallback ändert keine Sicherheitsfrist; bestehender Owner-Wächter und RTP-Prüfung bleiben aktiv. Pending-Retry, Gate-Widerruf, Join und DONE unverändert. Native Hardwarewirkung offen.

### D10c – optionale Performance-Diagnose (15.12.2026)

Keine Autorisierung durch Diagnose. Bestehende Gate-/IPC-/Frische-/Lease-Prüfungen und Lock-Reihenfolge bleiben erhalten; Zeitmessung innerhalb des RTP-Callbacks, Profilzusammenfassung nach Gate-Rückkehr. PTS-Metadaten begrenzt und nur im RAM, aggregierte relative Zeiten/Zähler im Log, keine Bild-/Toninhalte, Schlüssel, Adressen oder absolute PTS. Pad-Probe-Fehler fail-closed; kein Vorlaufversand und kein neues Protokoll. Native Diagnosewirkung offen.

### D10c – Motion-Isolation (16.12.2026)

--lab-no-motion nur explizites zeitbegrenztes Labor; keine fingierte Gesundheit, Motion UNAVAILABLE/lab_motion_disabled und Core DEGRADED. Keine Veränderung der Medienautorisierung, Frische, TLS, IPC-Tokens oder Cleanup-Bedingungen. Sonderabschluss nur bei absichtlich deaktivierter Motion, frischem VOX und beiden aktiven verfügbaren Medienpfaden, kein Ausnahmepfad für echte Fehler. Keine Produktfreigabe, kein Einsatz am Kind.

### D10c – Fragmentdiagnose (16.12.2026)

Optionale vergleichende Diagnose ändert keine Freigabe. Gate-/IPC-/TLS-/Frische-/Lease-/Puffergrenzen und sichere Cleanup-Reihenfolge bleiben erhalten. Vorlauf weiterhin verworfen; nur neun begrenzte AU-Metadatensätze, keine Bild-/Toninhalte, absoluten PTS, RTP-Header/Sequenznummern oder Adressen im Bericht. Probeausnahme fail-closed. Sink-Marker ist kein Nachweis erfolgreicher Übertragung. Keine Produktfreigabe.

### D10c – VOX-Isolation (16.12.2026)

--lab-no-vox nur expliziter begrenzter Laborvergleich; VOX UNAVAILABLE/lab_vox_disabled, kein fingierter Fortschritt. Keine Änderung von Medienfreigaben, echten Capture-/Encoder-Prüfungen, IPC/RTP-Generation, TLS, Lease-/Frischegrenzen oder Cleanup. Core-Sonderabschluss nur bei exakt erwarteten frischen Analysezuständen und beiden frischen aktiven Medienpfaden, kein Ausnahmepfad für echte Fehler. Keine Produktfreigabe.

### D10c – Referenzstart (16.12.2026)

Optionales begrenztes Labor: Vorlaufproben nach mTLS/Pin, keine Live-Quellen vor READY, alle Vorlauf-RTP verworfen. Gestufte Grants ausschließlich bei realer Quellen-/Encoder-Gesundheit und OFF-Ack; einmalige Bindung der ersten IPC-Epoch und je Track des ersten Grants. Verlust/Wechsel gebundener Grants, Stale, unbekannte PTS, Lease-/Heartbeat-/Route-Fehler bleiben fail-closed. Keine fingierte Gesundheit, kein vorzeitiges DONE, keine Lockerung von Sicherheitsgrenzen. Native Prüfung offen, keine Produktfreigabe.

### D10c – Erweitertes Diagnosefenster (16.12.2026)

--trace-fragments nun max. 33 AU-Metadatensätze (statt neun), zusätzlich feste einmalige Zeit-/CPU-Marken und je Track höchstens zwei Kapazitätsdatensätze. Keine Medien-/Header-/absolute RTP-Sequenz-/PTS-Aufzeichnung oder neuen Protokolldaten. Keine Änderung der Autorisierung, Medienfrische, Retry-Grenzen, Puffer, TLS, Lease oder Cleanup. Diagnoseaufwand auf Hardware prüfen; kein Einsatz am Kind.

### D10c – Native RTP-Prüfung im Labor

Nur die lokal gebaute Bibliothek aus vertrauenswürdigem Quellstand laden.
Der native Code läuft mit den Rechten des Laborbenutzers. Je Prozess ist
eine Sitzung zulässig. Die C-Prüfung nutzt von Python gemeldete IPC-Freigaben,
monotone Fristen und die PTS-Zuordnung. Sie ersetzt keine Authentifizierung.
Ein ungültiges Live-Paket kann die gesamte Sitzung dauerhaft sperren.
Bereits weitergeleitete Pakete lassen sich nicht zurückholen. Vor Freigabe
Widerruf unter Last, gleichzeitigen Stopp und Speichergrenzen am Pi prüfen.

N1.2 unterscheidet im Shadow-Bericht eine nachgewiesene Kapazitätssperre
zwischen den Prüfungen von Fehler 16. Beide Fälle verwerfen die Gruppe.
Der erste Widerruf ist endgültig, auch bei zwei positiven Einzelentscheidungen
mit Sperre vor dem Vergleich. Die Diagnose öffnet keine Sitzung erneut.

N3.1 markiert nur einen geprüften Android-STOP als regulär. Der Besitzer
signalisiert den Workern den Abbruch und sperrt RTP vor dem Join. Bereits
laufende appsrc-Aufrufe können zurückkehren. Die Pipeline darf erst nach
Worker-Ende abgebaut werden. Vorliegende Fehler bleiben meldepflichtig.

### N4 – lokale Audioverarbeitung

Nur explizit nach dem authentifizierten Referenzstart im Android-Labor.
Die native Bibliothek läuft mit den Rechten des Laborbenutzers. ALSA bleibt
auf validierte hw-Geräte beschränkt. Keine automatische XRUN-Recovery,
kein Schreiben von Medien auf Datenträger, keine neuen Netzwerkpfade.
Jede PCM-Queue gehört genau einer Quell- und Opus-Generation. Bei Widerruf
bleiben die Prüfungen im Supervisor, bei der kodierten Ausgabe und am
RTP-Pad wirksam. Die Quelle überschreibt die Mono-Ansicht beim nächsten
Lesen. Nur die synchrone Gesundheitsprüfung darf die Ansicht verwenden.
Auf dem Pi sind Aufnahmefehler, Generationstausch und STOP unter Last zu testen.

### I4.5.1 – Grenzen der Sitzungsprüfung

Die Laborsitzung darf ausschließlich Status lesen. Control erhält ein eigenes
flüchtiges Schreibverzeichnis, keinen Schreibzugriff auf den Core-Status.
Die lokale Kandidatenprüfung vertraut dem Control-Prozess und ist kein
Berechtigungsnachweis gegenüber Media. Keine Peer- oder Sitzungskennungen
im Journal. Eine kompromittierte Control-Instanz könnte Kandidaten vortäuschen.
Deshalb darf der Nachweis allein weder Encoder noch Transport freigeben.
Vor Medienausleitung müssen Empfängerrecht, Widerruf, frische Sitzung und
Medienhandshake unabhängig geprüft werden. Keine neue Kryptografie.

### I4.6.10 – Verbindungsdiagnose im Android-Labor

Der explizite Verbindungsversuch startet die Aufzeichnung. Automatische
Wiederverbindungen gehören zum selben Lauf. Das Beenden der Überwachung
schließt die Erfassung. Lokale Daten bleiben in noBackupFilesDir bis zur
Rotation, manuellen Löschung oder Entfernung der App-Daten. Vier Segmente
mit je etwa 8 MiB, temporäre Kopie für den vom Nutzer ausgelösten Export.
Exportierte Dateien separat schützen und löschen. Zeitpunkte und
Bewegungs- und Geräuschereignisse können Anwesenheit erkennen lassen.
Keine Bild-, Ton- oder Paketaufzeichnung, SSIDs, BSSIDs, Adressen,
Sitzungs-UUIDs, SDP oder Zugangsdaten ins Journal übernehmen.

Die Routenprüfung läuft nach der ersten synchronen Prüfung separat.
Ein negativer oder mindestens eine Sekunde alter Nachweis stoppt die
Signalisierung. Bei blockiertem Freigabezugriff nach 150 ms abbrechen.
Die bestehende Mikrofreigabe, Heartbeats und Altersgrenzen bleiben
unverändert. Videopakete nach dem Warten einzeln erneut prüfen.

### I4.6.11 – Wiederanlauf und Installation

Der Watchdog erteilt keine Freigabe. Bei Spurwechsel werden die alten
RTP-Zuordnungen verworfen. Ein neuer Erfassungszeitpunkt begrenzt die
Wiederaufnahme. Video benötigt erneut ein frisches IDR mit gültigem Profil.
Freigaben, Empfängerbindung, Ereignisprüfung und Widerruf gelten weiter.
Diagnosen enthalten Metadaten und Zeitwerte, keine Medien.

Die Installation setzt umask 022 für Programmdateien und prüft ausgewählte
installierte Module gegen den Checkout und beide Bibliotheken gegen den
lokalen Build. Das ist keine Herkunftsprüfung. Nur vertrauenswürdigen
Quellstand verwenden. Der Updateweg über local_services.sh prüft das
Dienstkonto vor dem Neustart. Bei Fehler ist kein automatisches Rollback
vorgesehen. Die WLAN-Vergleichseinstellung wird nicht dauerhaft gespeichert.

### I4.6.12 – Widerruf im nativen Sender

Jede Übergabe trägt die kürzeste geltende Frist und eine lokale Revision. Sperren erhöhen die Revision, verwerfen wartende Einheiten und leeren die PTS-Freigaben. Damit kann eine schon entnommene Einheit nach Widerruf keinen neuen Eintrag erzeugen. Bereits an appsrc übergebene Daten unterliegen weiter der RTP-Prüfung. Bereits gesendete Pakete lassen sich nicht zurückholen. ICE-Nachprüfung hält die Vorschau gesperrt und den Ton stumm. Keine verlängerte Freigabe und keine zusätzlichen Rechte aus den Messdaten.

### UPS-2 – Gerätegrenze

babycam-ups und die Nachprüfung babycam-shutdown erhalten zusätzlich I²C-Zugriff über die Gruppe i2c und DeviceAllow für /dev/i2c-1. Diese Freigabe betrifft den Bus und isoliert keine einzelnen Adressen oder IOCTL-Befehle. Der Treiber selbst fordert ausschließlich Registerlesevorgänge am INA219 an. Kein Netzwerkzugang zum LAN, keine TLS-Zugangsdaten. Die bestehende Gerätesperre von Core und Control bleibt erhalten. Austausch als atomar ersetzte Datei in /run/babycam-ups mit Modus 0640. Die Statusdatei erteilt keine Medien- oder Abschaltrechte.

Die lokale Datei critical weckt über eine systemd-Path-Unit lediglich eine zweite Prüfung. ExecCondition misst mit eigenem dynamischen Benutzer direkt am Sensor. Nur bei Erfolg führt systemd den fest vorgegebenen privilegierten Befehl systemctl --no-block poweroff aus. Kein sudo für den Messdienst, kein Fernbefehl. Beide Messungen nutzen denselben Sensor. Ein systematischer Messfehler kann die Überwachung beenden. Software ersetzt keinen Zellschutz.
