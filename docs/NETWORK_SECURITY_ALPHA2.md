# Sichere Netzwerkkommunikation – Laborprofil Alpha 2

Stand 03.12.2026 | Spezifikationsentwurf 0.1 | D19 vorgeschlagen | Nicht implementiert, nicht getestet.

Dieses Dokument ist der gemeinsame Schnittstellenentwurf für Android und den externen Kinderclient-Simulator. Nach Review gilt es als Implementierungsvertrag für das Laborprofil. Normative Wörter MUSS/DARF NICHT gelten innerhalb dieses vorgeschlagenen Profils, nicht als bereits beschlossene Produktarchitektur. R02/R03/R06/R07/R08/R14/R15/R16/R18 bleiben verbindlich. Keine echten Kinder-, Audio- oder Videodaten. Keine Änderung des bestehenden lokalen Core/Media-IPC.

## 1. Abgrenzung und Aufbau

Android ist WSS-Client; jeder Simulator ist ein eigenständiger WSS-Server und repräsentiert genau einen simulierten Kinderclient. Mehrere Instanzen auf demselben Rechner sind über unterschiedliche Ports, IDs und Zertifikate möglich. Standardport TCP 8443, Endpoint /lab/v1, WebSocket-Subprotokoll babycam.lab.v1. Nur lokales WLAN (LOCAL_ONLY), kein Relay, kein Cloudkonto, kein STUN/TURN, keine externe DNS-Anfrage, keine Medien und kein Remote-Administrationsendpunkt. Der Simulator ist NICHT der spätere Signaling-/TURN-Server. Interne Alpha-1-Simulation bleibt als getrennter Modus. Laboridentitäten dürfen nicht in den produktiven PeerStore gelangen.

## 2. Transport und Vertrauensmodell

TLS 1.3 ausschließlich, WebSocket nach RFC 6455 (HTTPS-Upgrade HTTP/1.1); kein ws://, keine Weiterleitungen, kein TLS-1.2-Downgrade, keine 0-RTT-Daten, keine Kompression. TLS-Endpunkte sind App und Simulator; keine TLS-terminierenden Proxys. Standard-TLS-Bibliotheken, keine eigenen Kryptoprimitiven. Client und Server prüfen Zertifikatskette, Gültigkeitszeitraum, Rollen/EKU und explizite Peer-Zulassung. TLS-Erfolg allein genügt nicht für Betriebsbereitschaft.

### Labor-PKI

- Eigene offline verwaltete Test-CA, ECDSA P-256/SHA-256 als interoperabler Kandidat; CA mit basicConstraints CA:true und keyCertSign. Je Simulator und App-Installation ein eigener ECDSA-P-256-Schlüssel und CA-signiertes Leaf-Zertifikat (CA:false, digitalSignature, EKU serverAuth bzw. clientAuth ausschließlich). Keine geteilten Leaf-Schlüssel. Empfohlene Gültigkeit Leaf 90 Tage, CA 1 Jahr; Uhrzeit korrekt einstellen; Ablauf führt zu Fehler, nie zu Umgehung.
- Eindeutige Geräte-ID: UUID v4, lowercase kanonisch (8-4-4-4-12). Server-Leaf besitzt DNS-SAN lab-<server_id>.babycam.test; Client-Leaf besitzt URI-SAN urn:babycam:lab:parent:<client_id>. Server-ID wird aus dem erwarteten DNS-SAN und der konfigurierten Zuordnung geprüft. Eine Rolle kann nicht aus einer JSON-Angabe gewählt werden. CA und Leaf-Schlüssel ausschließlich für Labor; nicht APK-Signierschlüssel, nicht spätere Ed25519-Identität.
- Zusätzlich zu CA-Prüfung: beidseitige Allowlist aus erwarteter ID, Rolle und SHA-256 des DER SubjectPublicKeyInfo (SPKI, 64 lowercase hex; keine Zertifikat-Seriennummer als Identität). Client erwartet exakt die konfigurierte Server-ID, Pin und DNS-SAN, Server vergleicht den Client-Pin und URI-SAN mit seiner Allowlist. Nur zugelassene Clients erhalten Upgrade/Anwendungsdaten; TLS-Clientzertifikat verpflichtend. Keine TOFU-Akzeptanz von mDNS oder neuem Zertifikat, kein permissiver TrustManager/HostnameVerifier.
- Android: CA und Server-ID/Pins über einen lokal vertrauenswürdigen Weg importieren, Client-PKCS12 (eigener Schlüssel, Leaf + ggf. Chain) mit Passwort über System-Dateiauswahl. Import zunächst in temporären Speicher; langfristige Ablage app-private verschlüsselt, AES-GCM mit Android-Keystore-Schlüssel oder geprüfter KeyChain/Keystore-Import (Machbarkeitsprüfung, keine exportierbaren Klartextdateien im App-Speicher). Kein Backup, kein Passwort in Logs; Nutzer löscht Transferkopien nach Import. Dedizierter SSLContext mit ausschließlich Labor-CA als Trust Anchor, Standard-PKIX-Validierung plus erwarteter Pin, normale HTTPS-Hostnameprüfung. Pin schon bei Server-Zertifikatsprüfung erzwingen (nicht erst nach Übermittlung von Anwendungsdaten); Peerprüfung zusätzlich nach Handshake. Keine globale Installation der Labor-CA in Android nötig. Falls API/Provider dies nicht zuverlässig unterstützen: blockieren, nicht abschwächen.
- Simulator: Python ssl.SSLContext(PROTOCOL_TLS_SERVER), minimum_version=maximum_version=TLSv1_3, CERT_REQUIRED, CA-Datei, eigenes PEM-Leaf/Chain und private PEM-Datei mit restriktiven Rechten. Vor Annahme der ersten Anwendungsnachricht TLS-Peerzertifikat auslesen, EKU/SAN/Pin und Zulassung prüfen; Upgrade möglichst bereits ablehnen. CA-Privatschlüssel niemals auf dem Simulator. TLS-Resumption für den Laborserver deaktivieren (TLS-1.3-Tickets z. B. num_tickets=0), keine Wiederaufnahme mit alten Berechtigungen. Jede neue Verbindung neu autorisieren.
- Manuelle Provisionierung über offline/vertrauenswürdigen Kanal; CA-Fingerprint und Peer-Pin unabhängig kontrollieren. Kein Download von Vertrauensmaterial vom noch nicht authentifizierten Server. Private Schlüssel/PKCS12/Passwörter nie in Git, GitHub-Assets, Testvektoren, Logs oder Chat. Kein gemeinsamer Default-Schlüssel. Zertifikatswechsel erfordert gültige CA-Kette und bei Schlüsselwechsel ausdrücklichen neuen Pin-Import. Widerruf entfernt Allowlist-Eintrag, beendet aktive Sitzung und verhindert Reconnect; kein automatischer Fallback. CA-Kompromittierung erfordert neue CA und Neu-Provisionierung. TLS schützt nicht vor einem kompromittierten berechtigten Endgerät oder DoS.

## 3. Discovery und WLAN-Bindung

Separater DNS-SD-Dienst _babycam-lab._tcp.local. (Android NsdManager: _babycam-lab._tcp.). TXT: id=<server_id>, profile=babycam.lab, version=1, model=simulator. SRV-Port wie konfiguriert; A/AAAA nur Verbindungshinweis, keine Vertrauensquelle. Keine Namen von Kindern, Pins, Geheimnisse oder Sensor-/Akkudaten im mDNS. Nur bereits provisionierte Server-IDs für Verbindungen verwenden. Neue Fundstellen lediglich als unbekannt anzeigen.

Manuelle Eingabe von IP/Port als Fallback; Identität bleibt vorab provisioniert. TLS-URL immer wss://lab-<server_id>.babycam.test:<port>/lab/v1, damit die normale Hostnameprüfung gegen den DNS-SAN funktioniert. Die App löst ausschließlich diesen erwarteten synthetischen Host über einen eigenen pro Peer/Netz begrenzten Resolver auf die aus NSD oder manuell gewählte IP auf (OkHttp Dns als Kandidat), kein System-DNS für diesen Namen. Kein TLS-Verbindungsaufbau zur IP als Hostname, kein Abschalten der Hostnameprüfung. IPv6 link-local nur mit korrektem Interface-Scope, sonst eindeutig ablehnen; IPv4 und global/ULA IPv6 nur auf zulässiger lokaler Route. Keine Loopback-/Multicast-/unspezifizierten Adressen als Remote-Endpunkte; keine externen Proxy- oder VPN-Umgehungen. Bei unklarer Netzzuordnung nicht verbinden.

Android: ConnectivityManager wählt explizites vom Nutzer vorgesehenes WLAN-Network (auch ohne INTERNET/VALIDATED); SocketFactory dieses Networks, keine Default-Network-/Mobilfunk- oder VPN-Fallbacks. Discovery auf dieses Netz beschränken bzw. Ergebnisse gegen Network/Route prüfen; bei älteren APIs, Mehrnetz-Situationen oder fehlender zuverlässiger Zuordnung sichere manuelle IP-Option oder Fehler. Nur on-link Ziele laut LinkProperties/Interface und eingegebener bzw. entdeckter Adresse zulassen; Routen und tatsächlichen Socket-Pfad in Paketmitschnitt prüfen. Kein globales process binding als Standard. HTTP-Proxy explizit deaktivieren für diese LAN-Verbindung. Bei Verlust/Wechsel des Network alle zugeordneten Sockets schließen, Discovery und Authentifizierung neu aufbauen. Android INTERNET, ACCESS_NETWORK_STATE, ggf. ACCESS_WIFI_STATE/Multicast- und lokale Netzwerkrechte je API prüfen. GrapheneOS-Netzwerkberechtigung kann zusätzlich entzogen sein; nicht umgehen. FGS-Typ und Voraussetzungen für reales connectedDevice-Netzwerk prüfen (Alpha-1-specialUse bleibt nur interne Simulation). Keine Aussage zur zuverlässigen Hintergrundkommunikation vor Gerätetest.

## 4. Wire-Vertrag (babycam.lab, Version 1)

UTF-8 JSON, genau ein Objekt pro WebSocket-Textnachricht, keine Binärnachrichten. Maximale vollständig zusammengesetzte Nachricht 16 KiB UTF-8, max. 8 Nachrichten/s je Richtung mit Burst 16 (Token Bucket, initial voll), max. 8 ausstehende Nachrichten je Sendewarteschlange, max. 2 s für blockierten Sendepfad. Bei Überlast keine unbeschränkten Puffer; Verbindung schließen und Zustand als Fehler anzeigen. Max. 4 gleichzeitige TLS/Upgrade-Versuche pro Instanz, 5 s Timeout je Verbindungs-/TLS-/Upgrade-/Hello-Phase; eine aktive Elternsitzung je Kamera (D08); weiterer autorisierter Zuschauer erhält HTTP 409 beim Upgrade oder Close 1008, kein Verdrängen. Max. 4 konfigurierte Kameras im App-Labor als Startwert, mindestens 2 testen. Limits sind Entwurfswerte.

Alle Nachrichten haben profile:"babycam.lab", version:1 (Integer), type, sender_id, boot_id (beide UUID v4), session_id (UUID v4, nur hello_request null). boot_id wird je Prozessstart neu erzeugt und bleibt bis Prozessende konstant; session_id pro akzeptierter WebSocket-Sitzung neu, serverseitig per CSPRNG. Nachrichtentypen und Pflichtfelder unten. Keine optionalen Felder außer ausdrücklich bezeichneten. Unbekannte oder doppelte JSON-Schlüssel, nicht spezifizierte Typen, falsche Typen, fehlende Felder, NaN/Infinity, ungültige UTF-8, übergroße Nachrichten oder Werte außerhalb der Grenzen führen zu Ablehnung/Verbindungsende, nie zu Fortschrittsaktualisierung. Bool ist kein Integer. Maximale Verschachtelung 6 Container; Arrays nur wo spezifiziert. Alle Integer 0..9007199254740991 (2^53-1) sofern nicht enger. Keine Client-Zeit mit Server-Zeit vergleichen. Keine Sequenz-Wraps; vor Überlauf neue Sitzung. JSON-Feldreihenfolge ohne Bedeutung; keine Signaturen über diese Labor-JSON (mTLS schützt Transport).

### 4.1 Nachrichten und Richtung

| type | Richtung | Zusatzfelder |
|---|---|---|
| hello_request | Eltern→Simulator, erste Nachricht | target_id: UUID; nonce: 32 zufällige Bytes als 64 lowercase Hex |
| hello_response | Simulator→Eltern | target_id: Client-UUID; nonce: Echo; session_id neu; simulated:true |
| heartbeat | beide | sequence: Integer >=1; uptime_ms: Integer (monoton pro boot_id); state: monitoring/degraded; bei Simulator zusätzlich health (s.u.) |
| heartbeat_ack | beide | sequence: exakt die empfangene Heartbeat-Sequenz; keine eigenen Status-/Ready-Flags |
| get_status | Eltern→Simulator | request_id: UUID v4, pro Anfrage neu |
| status | Simulator→Eltern | request_id: UUID v4 (Antwort) oder null (Push); simulated:true; health; battery; event |
| error | Simulator→Eltern (nach Hello) | code: busy/unsupported/invalid_request/internal_error; request_id: UUID oder null |

health: genau camera, microphone, motion_detector, sound_detector (bool), last_frame_age_ms, last_audio_age_ms (Integer oder null). Simulierte gesunde Werte: vier true und Alter <=2000 ms Kamera / <=1000 ms Audio; null/false/Überschreitung bedeutet simulierten Sensorfehler. Keine tatsächlichen Sensoren. heartbeat.state=degraded wenn health nicht gesund; Widerspruch verwerfen. Eltern-heartbeat ohne health; state bezieht sich nur auf Testdienst-Fortschritt, monitoring ist keine Freigabe. ACK ist Transportfortschritt, kein Beweis gesunder Sensoren.

battery: genau percent (Integer 0..100 oder null), measurement_valid (bool), external_power (bool oder null), charging (bool oder null). measurement_valid=false verlangt percent=null; true verlangt percent != null. charging=true setzt external_power=true voraus. Akkuwerte sind ausschließlich Simulation. Kein voltage/remaining_minutes in Lab-v1; bei Bedarf später versionieren. event: genau motion/sound (bool); aktuelle Zustände, keine Ereignishistorie, keine Medienanforderung. Änderung im nächsten Status sofort melden; Status-Push alle 10 s ab Hello sowie bei Änderung. Bei mehr als 2 Zustandsänderungen/s auf letzten Zustand zusammenfassen (max. 500 ms bis Push); Fehler im heartbeat bleibt unabhängig. Keine Kommandos für Hardware, Livebild, Reboot oder Konfigurationsänderung im Laborprofil; Simulatorsteuerung ausschließlich lokal am Simulator.

### 4.2 Sitzungsaufbau

1. TCP/TLS inkl. mTLS, Pin-/Rollenprüfung, WSS-Upgrade und exakt vereinbartes Subprotokoll. Kein akzeptierter Wechsel auf Produktprofil.
2. App sendet hello_request innerhalb 5 s. sender_id muss zur zertifizierten Client-ID passen, target_id zur Server-ID, session_id=null. Server antwortet hello_response mit eigener sender_id/boot_id, target_id der App, nonce unverändert, neuer session_id und simulated=true. App prüft alle Felder; keine zweite Hello innerhalb derselben Verbindung. Beide speichern die Peer-boot_id aus Hello; Änderung innerhalb einer Sitzung ist Protokollfehler.
3. App sendet get_status mit neuer request_id; Server antwortet mit vollständigem Status innerhalb 2 s. Beide senden unabhängig ab Hello alle 2 s Heartbeats, erste sofort. Jeden gültigen Heartbeat sofort ack-en (auch bei Sensorfehler). Empfangs- und Sendereihenfolge über getrennte, begrenzte Tasks; keine blockierende UI. Kein Rückstau alter Heartbeats nach Suspend.
4. App zeigt SYNCING bis vollständiger korrelierter Status und frischer Peer-HB/ACK vorliegen. Danach nur SIMULIERT: Testverbindung OK, niemals READY für echte Überwachung. Unaufgeforderter Status ersetzt nicht die initiale oder Wiederherstellungs-Snapshotantwort. Server erhält kein Anwendungs-Ready-Signal; er überwacht die Eltern-HB/ACK getrennt.

### 4.3 Beispiele (synthetische IDs, keine Schlüssel)

```json
{"profile":"babycam.lab","version":1,"type":"hello_request","sender_id":"11111111-1111-4111-8111-111111111111","boot_id":"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa","session_id":null,"target_id":"22222222-2222-4222-8222-222222222222","nonce":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"}
```

```json
{"profile":"babycam.lab","version":1,"type":"hello_response","sender_id":"22222222-2222-4222-8222-222222222222","boot_id":"bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb","session_id":"cccccccc-cccc-4ccc-8ccc-cccccccccccc","target_id":"11111111-1111-4111-8111-111111111111","nonce":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","simulated":true}
```

```json
{"profile":"babycam.lab","version":1,"type":"heartbeat","sender_id":"22222222-2222-4222-8222-222222222222","boot_id":"bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb","session_id":"cccccccc-cccc-4ccc-8ccc-cccccccccccc","sequence":1,"uptime_ms":4000,"state":"monitoring","health":{"camera":true,"microphone":true,"motion_detector":true,"sound_detector":true,"last_frame_age_ms":20,"last_audio_age_ms":10}}
```

```json
{"profile":"babycam.lab","version":1,"type":"heartbeat_ack","sender_id":"11111111-1111-4111-8111-111111111111","boot_id":"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa","session_id":"cccccccc-cccc-4ccc-8ccc-cccccccccccc","sequence":1}
```

```json
{"profile":"babycam.lab","version":1,"type":"get_status","sender_id":"11111111-1111-4111-8111-111111111111","boot_id":"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa","session_id":"cccccccc-cccc-4ccc-8ccc-cccccccccccc","request_id":"dddddddd-dddd-4ddd-8ddd-dddddddddddd"}
```

```json
{"profile":"babycam.lab","version":1,"type":"status","sender_id":"22222222-2222-4222-8222-222222222222","boot_id":"bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb","session_id":"cccccccc-cccc-4ccc-8ccc-cccccccccccc","request_id":"dddddddd-dddd-4ddd-8ddd-dddddddddddd","simulated":true,"health":{"camera":true,"microphone":true,"motion_detector":true,"sound_detector":true,"last_frame_age_ms":20,"last_audio_age_ms":10},"battery":{"percent":76,"measurement_valid":true,"external_power":false,"charging":false},"event":{"motion":false,"sound":false}}
```

## 5. Zeitlogik, Fehler und Wiederverbindung

- Beide Peers senden Heartbeats unabhängig alle 2000 ms (kein Ping-Pong-Takt). Pro Richtung sequence beginnt bei 1 je Sitzung, streng steigend, uptime_ms nicht rückläufig. HB mit alter/gleicher Sequenz oder ACK auf nicht mehr aktuelle Sequenz wird ignoriert und zählt nicht als Fortschritt; falsche Sitzung/ID/boot_id führt zum Abbruch. ACK zählt nur einmal und nur für den zuletzt tatsächlich gesendeten eigenen Heartbeat innerhalb <4000 ms seit dessen lokalem Sendezeitpunkt (bei späterem Ping ist vorherige Sequenz nicht mehr aktuell). WebSocket-Ping/Pong und beliebige Statusmeldungen zählen nicht. Empfangszeit monotone lokale Uhr, Android elapsedRealtime, Simulator monotonic; keine Zeitstempel des anderen Geräts als lokale Frist. Alte Socket-Callbacks über lokale generation ID verwerfen. Bei Zeitgeberlücke vor Verarbeitung neuer Daten Fristen auswerten.
- Unabhängige Zeitgeber für letzten gültigen Peer-HB und letzten gültigen ACK, Start der Überwachung als Basis solange keine gültige Nachricht vorliegt. Warnung bei einem Alter >=4000 ms, Alarm >=6000 ms; ab Überwachungsstart, nicht erst ab erfolgreichem Verbindungsaufbau. Connect/Hello dürfen diese Fristen nicht zurücksetzen. Bei bekanntem Transportverlust sofort sichtbar DEGRADED/RECONNECTING, Alarm spätestens zur bisherigen 6-s-Frist; Authentifizierungsfehler sofort sichtbarer Alarm und manuelle Korrektur erforderlich. Sensorfehler bei gültigem HB/Status sofort als eigener Alarm. Kein Alarm wegen bewusstem Stop; Stop zeigt „nicht überwacht“. Monitortick Ziel 250 ms, reale Alarmzeiten inkl. OS-Scheduling messen; Grenzwertüberschreitungen dokumentieren, nicht als bestanden markieren.
- Bei 6-s-Link-/ACK-Timeout alte Sitzung schließen und neue aufbauen, Alarme bleiben aktiv; kein Gesundschreiben durch gepufferte TCP-Daten. TCP head-of-line kann verzögern; diese Labormessung ist kein Nachweis für ungeordnete WebRTC-DataChannels. Retry je Kamera 1,2,4,8,15 s (danach max.15 s), Jitter 0..20 % der jeweiligen Wartezeit nach unten, nur ein laufender Versuch; bei stabiler neuer Sitzung (HB/ACK + Status) zurücksetzen. Netzwechsel triggert sofortigen Versuch wenn neues zulässiges WLAN vorhanden; Auth-/Pin-/Versionsfehler nicht blind wiederholen. Keine parallelen Versuche für denselben Peer.
- Alarm für Linkverlust erst nach neuer mTLS-Sitzung, frischem korreliertem Status und HB/ACK dieser Sitzung aufheben; Sensoralarm erst nach neu angefordertem gesundem Status und gesunden HB sowie frischem ACK nach dem Fehler (ggf. Status erneut anfordern). Vorhandene Fehler bleiben sonst sichtbar. Status älter >=30 s: Akku und Ereignisstatus unbekannt, separater Statusfehler; get_status neu anfordern, bei Ausbleiben sichtbar alarmieren. Initiale/Recovery-Statusanfrage Timeout 2 s, maximal eine ausstehend; nach Timeout Fehler und erneuter Sitzungsaufbau. Unaufgeforderte status-Pushes zählen als Statusfortschritt nur in aktueller Sitzung; unbekannte oder nicht mehr ausstehende request_id ignorieren. Alte Werte nach Disconnect nie als aktuelle Messung anzeigen.
- Bei WSS-Protokollfehler Close 1002, ungültige UTF-8 1007, Größenlimit 1009, Policy/Auth nach Upgrade 1008, interne Fehler 1011, bewusstes Ende 1000. Vor Upgrade TLS-/HTTP-Fehler ohne Geheimnisse; keine Detailausgabe zu gültigen Pins/IDs. Fehlertexte lokal aus Codes ableiten. Kein Klartext-Fallback. Neustart erzeugt neue boot_id; Identität und Zulassung bleiben bestehen. Verbindungsabbrüche beider Richtungen und verlorene ACKs getrennt sichtbar.
- Pro Kamera unabhängige Zustandsmaschine, monotone Zeitmessung und Alarm; kein stilles Verdrängen. Simulator lokal meldet fehlenden Eltern-HB/ACK ebenfalls. Ein lokaler Testalarm muss unabhängig vom Netzwerk möglich sein. App bleibt im Laborstatus, zeigt bei gesperrtem Display die Meldungen und Ton wie Alpha 1; echte Netztests sind neu. Konfigurierbare verzögerte Störung 15 s bis mindestens 30 min (auch serverseitig) für Dauer-/Doze-Prüfung.

## 6. Übergabe an Testserver-Entwicklung (separater Chat)

Noch kein Servercode. Empfohlener Pfad simulator/ (nicht server/signaling oder server/turn), Python 3.11+ (vorhandene Python-CI), ssl + gepflegte WebSocket-Bibliothek (z. B. websockets) und zeroconf für DNS-SD; Versionen und API bei Implementierung prüfen. asyncio, unabhängige Heartbeat-/Empfangs-/Frist-Tasks, kein eigener TLS- oder WebSocket-Stack. Konfiguration: bind_address, port, server_id, server_cert, server_key, ca_cert, allowed_clients[{client_id,spki_sha256}], optional mDNS/interface. Schlüsselpfade lokal, CA offline. Standard nur explizites Labornetzinterface, keine automatische Portfreigabe. Mehrere Instanzen mit separater Identität/Port. Optional externe Eingabe von Störungen via lokaler Konsole (keine ungesicherte HTTP-Admin-Schnittstelle).

Notwendige Testfunktionen: normal, Linkabbruch (Socket schließen), stumm (keine HB/ACK), ACK unterdrücken bei weiterlaufenden HB, Sensorfehler einzeln, Batterie-/Ereignisstatus ändern, verzögerter Fehler, Wiederherstellung, Prozessneustart. Fehlerzustände bleiben lokal kontrollierbar; keine echten Hardwarezugriffe. Testvektoren für falsche Zertifikate/Pins, falsche Session/boot_id, Duplikat/Replay, alte ACKs, ungültige Nachrichten und Limits; negative Tests nur mit künstlichen Daten. Logs: monotone Zeit seit Prozessstart, anonymisierte Peerkennung, Ereignis-/Fehlercode, HB-/ACK-Alter, keine Payloads/Geheimnisse. Unit-Tests, lokale TLS-Interop-Tests, echte WLAN-Tests separat. App- und Simulator-Teams lesen diese Datei und [PROTOCOL.md](PROTOCOL.md); Abweichungen vor Implementierung gemeinsam dokumentieren. Keine Serverentwicklung in diesem Aufgabenbranch.

## 7. Übergang zum Produktprotokoll

Labor-mTLS ist bewusst **nicht** das endgültige Pairing. Die bestehende Ed25519-Identität und QR-/Taster-Kopplung bleiben Entwurfsvorgaben (D14/O05). Vorgeschlagene Richtung für den folgenden Security-Review:
- Individueller persistenter Ed25519-Schlüssel, QR mit Geräte-ID, öffentlichem Schlüssel, zusätzlicher TLS-SPKI-Bindung und zufälligem 128-Bit-Pairing-Geheimnis. QR-Format, Herstellung und Austausch noch zu entscheiden. TLS-Verbindung mit aus QR außerhalb des Netzes verifiziertem Schlüssel/Pin (nicht mDNS), physisches 120-s-Fenster, Rate-Limits, Nutzerbestätigung. Geheimnis ausschließlich über authentifizierten TLS-Kanal; einmaliger Verbrauch atomar, neue Geheimnisse bei erneuter Paarung. Beide Seiten beweisen Besitz ihrer Identitätsschlüssel, speichern Peer-Rolle/Zulassung, kein Standardpasswort. App-Schlüsselablage gemäß D14. Keine Weitergabe von WLAN-Daten vor Authentifizierung.
- Für lokale und externe Signaling-Verbindungen gegenseitige signierte Challenges mit frischen zufälligen Nonces, Rollen, beiden Peer-IDs, Protokollversion und neuer Sitzung. Signierte SDP-Angebote/Antworten (vollständiges SDP inkl. DTLS-Fingerprint), ICE-Kandidaten, ICE-Restart und Nachrichtenfolge an Sitzung und beide Identitäten binden. Kandidat: Ed25519 nach RFC 8032 über RFC 8785 kanonisches JSON mit expliziter Domain-Trennung; konkretes Transcript, Kodierung, Replay-Fenster, Negativvektoren und Zustandsautomat vor Umsetzung separat spezifizieren/reviewen. Nicht als fertiges Kryptoprotokoll betrachten.
- DTLS-SRTP schützt Medien direkt zwischen Endgeräten, SCTP/DTLS die DataChannels. Signaling-/TURN-Server darf keine Medien oder DataChannel-Nutzdaten entschlüsseln; WSS zum Relay allein ist keine Peer-Authentifizierung. Signiertes SDP verhindert unerkanntes Austauschen von Fingerprints nur bei korrekter Peer-Vertrauensbindung und Implementierung. Signaling-Metadaten können für den Server sichtbar sein; zusätzliche Vertraulichkeit dort gesondert bewerten. Relay-Rendezvous ohne mDNS, kurzlebige TURN-Credentials, Quoten und keine Cloud-Abhängigkeit im lokalen Betrieb bleiben O06/O12.
- Produkt: _babycam._tcp.local., lokales TLS 8443, externe WSS/TURN gemäß PROTOCOL.md; LOCAL_ONLY, AUTO (explizit erlaubt), DIRECT. Control zuverlässig/geordnet, Heartbeat ungeordnet/maxRetransmits=0. Gemeinsame fachliche HB-/Status-/Alarmmodelle aus Labor wiederverwenden, nicht dessen PKI, Laborpfad oder TCP-spezifische ACK-Annahmen ungeprüft übertragen. Echter Produkt-READY erst bei authentifizierter Sitzung, gesunder Erkennung und frischen Nachweisen. Peer-Widerruf, Rollen/Lease, Werksreset, Schlüsselrotation, Signaling-Schema, Provisionierung und externe Prüfung bleiben offen.

## 8. Referenzen und Freigabe

TLS 1.3: RFC 9846 (ersetzt RFC 8446), https://www.rfc-editor.org/rfc/rfc9846.html
WebSocket: RFC 6455, https://www.rfc-editor.org/rfc/rfc6455.html
DNS-SD/mDNS: RFC 6763 / RFC 6762
WebRTC Security Architecture: RFC 8827, https://www.rfc-editor.org/rfc/rfc8827.html
Ed25519: RFC 8032; JSON Canonicalization Scheme: RFC 8785.
Android Network: https://developer.android.com/reference/android/net/Network
Android NSD: https://developer.android.com/reference/android/net/nsd/NsdManager

Keine Implementierung, kein Netzwerk- oder Sicherheitstest erfolgt. Vor Server-/App-Umsetzung D19 und Wire-Details reviewen; vor Einsatz mit echten Medien vollständiges Produktprotokoll und Sicherheitsreview. Tests T39–T44 ergänzen T26/T37/T38; keine Produktfreigabe.

## Android-Implementierungsnotiz Abschnitt 2

Der Import nutzt das bestehende lokale Generatorformat client.p12, ca.pem und peers.json, beschrieben in [ANDROID_LAB_IDENTITY.md](ANDROID_LAB_IDENTITY.md). Direkte P-256-Labor-CA ohne Zwischenstellen, unabhängiger Fingerprint-Abgleich und AES-GCM-Ablage. TLS-Authentifizierungsbaustein implementiert, WSS-/WLAN-Adapter und Android-Interop offen. Keine Änderung des Wire-Vertrags.

## Android-Implementierungsnotiz Abschnitt 3

[ANDROID_NETWORK.md](ANDROID_NETWORK.md): direkte WSS-Verbindung über zuvor authentifizierten TLS-Socket und Java-WebSocket, manuelle lokale IPv4 mit provisioniertem Port/Peer, WLAN-Network-Bindung, keine DNS-Auflösung, gemeinsame 5-s-TCP/TLS/Upgrade-Frist als strengere Laborgrenze. Discovery/IPv6 noch offen. Keine Wire-Änderung; Geräte- und Sicherheitsabnahme offen.
