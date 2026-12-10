# Android-Testplan
Stand 30.11.2026. Vollständige Abnahmetests offen; Ziele vorgeschlagen. Android-Tests T23–T38 ergänzen T01–T22; Teilnachweise siehe Testergebnisse. T37/T38 ersetzen die früher kollidierenden Android-IDs T21/T22.

| ID | Bezug | Aufbau und Erwartung |
|---|---|---|
| T37 | R08/R16 | FakeClock/Transport: Heartbeat 2 s, Warnung 4 s, Alarm 6 s; Replay, alte Sitzung, einseitiger ACK-Ausfall, boot_id-Wechsel; kein falsches READY. |
| T38 | R08/R16 | Display aus, App im Hintergrund, Doze erzwungen und natürlich, Akkuoptimierung/OEM; tatsächliche akustische/optische Alarmzeit messen, bei Überschreitung nicht freigeben. |
| T23 | R08/R16 | Prozesskill, Force-stop, Task-Manager, Neustart; Ausfallgrenzen dokumentieren; nach Wiederstart kein READY ohne frische Sitzung; Kinderclient meldet ACK-Verlust. |
| T24 | R03/R04 | LAN ohne Internet, Client Isolation, Relay-Ausfall, mDNS blockiert; Paketmitschnitt: LOCAL_ONLY keinerlei externe App-Verbindungen; AUTO nur autorisierte Route. |
| T25 | R05 | Smartphone Station am Kinderclient-AP, optional Android-Hotspot; mehrere Kameras, kein Internet, Mobilfunk parallel, AP-Verlust; keine unerlaubte Route. |
| T26 | R06/R07 | Falscher QR, abgelaufenes Fenster, TLS/SDP/ICE-Manipulation, Replay, falscher Peer, Widerruf; keine Medien; Schlüssel-/Backup-Prüfung. |
| T27 | R01/R02/R10 | GStreamer H.264 1080p25/Opus; Event <1 s Ziel, Nachlauf 30 s, Lease 120 s, Leerlauf ohne Medien-RTP; IDR, Audio/Video-Latenz nach T19 messen. |
| T28 | R15 | Zwei Kameras, gleichzeitige Events und Fehler, anderer Zuschauer; unabhängige Alarme, eindeutige Audioquelle, keine stille Verdrängung, Ressourcen messen. |
| T29 | R14 | Telefonakku, Ladebetrieb, ungültige/30 s alte Kamerawerte; unbekannt statt 0, Warnstufen getrennt. |
| T30 | R08/R16 | Notification verweigert, Kanal stumm, DND, Headset/Bluetooth, Anruf, AudioFocus-Verlust; Testalarm und sichtbare Einschränkung; keine falsche Freigabe. |
| T31 | R18 | Dateisystem, Backup, Logs, Crashberichte und Netzwerk nach Ereignissen prüfen; keine Aufnahmen, Geheimnisse oder Telemetrie. |
| T32 | R08/R12/R16 | 8 h Nachtprofil, Display aus, zwei Kameras; Akkuverbrauch, RAM, CPU, Temperatur, Wiederverbindungen, Alarmzeiten protokollieren. |
| T33 | R08/R16 | Rotation, UI-Neustart, Binder-Neuverbindung, schnelle Netzwechsel; Service bleibt Besitzer, keine doppelten Sitzungen, alte Callbacks ignoriert. |
| T34 | R08/R09/R10 | Sensorfehler bei intaktem Link, eingefrorene Frames im Stream, Medienpause im Leerlauf; Fehler sichtbar/akustisch, kein falsches Livebild. |
| T35 | R05/R16 | API 29, 33, 34/35 und aktuelle Zielplattform inkl. lokaler Netzberechtigung; Rechte entziehen, Setup abbrechen; verständliche Fehler und kein stilles Ausweichen. |

Matrix: Emulator für Logik/UI; mindestens drei reale Geräte unterschiedlicher OEMs (ältestes unterstütztes Android, aktuelle Version, aggressives Energiemanagement), jeweils Netz-/Audio-/Hintergrundtests. Simulator nur für Entwicklung, reale Kinderclients für Interop und Abnahme. Je Test Build, SDK/OEM, Netzaufbau, Zeitmessung, Soll/Ist, Ergebnis und anonymisierte Logs dokumentieren. Freigabeblocker: nicht zuverlässige Alarmierung im vorgesehenen Betriebsprofil, Authentifizierungsfehler, unerlaubte Netzroute, Datenleck oder falsches READY. Nicht beherrschbare OS-Einschränkungen ausdrücklich dokumentieren und betroffene Geräte/Betriebsmodi nicht freigeben.

## Laborprototyp 0.1.0-alpha.1 (01.12.2026)

10 Unit-Testmethoden für T37/T28-Teilaspekte: Grenzwerte, Start ohne Kontakt, einseitiger ACK-Ausfall, Duplikate/fremde Sitzung, frische Wiederverbindung, Sensorfehler, Kameraisolation, verzögerter Ausfall, persistente Zeitgeberlücke und keine rückdatierten Heartbeats. Keine echte Wire-Authentifizierung/boot_id-Validierung; T37 bleibt offen. CI führt Tests und Lint aus; Geräteprüfung T38/T23/T29/T30/T32/T33/T35 offen. Messanleitung in [Labor-App](../mobile-app/android/README.md). Neue T36 (D16): APK-Signatur und SHA-256 prüfen, GitHub-Installation, Update mit gleicher Signatur und erhöhtem versionCode, keine Geheimnisse in Logs/Assets; offen. Keine Freigabe allein aufgrund der Unit-Tests.

## Manueller Testlauf 03.12.2026

Siehe [Android-Testresultate](ANDROID_TESTRESULTS.md): 10 von 12 qualitativen Laborteiltests auf Google Pixel 9a mit GrapheneOS laut Nutzer bestanden, Vibration und 30-min-Hintergrundtest offen. T37/T38/T28/T30/T34 teilweise nachgewiesen; T36 Release/Installation teilweise nachgewiesen. Keine vollständige Abnahme, keine verifizierten Alarmzeitmessungen oder Doze-Dauerprüfung.

## Alpha 2 – sichere Netzwerkkommunikation (T39–T44, alle offen)

| ID | Bezug | Prüfung und Erwartung |
|---|---|---|
| T39 | R06/R07 | Gültige mTLS-Peers verbinden; fehlende/falsche CA, falscher Pin, SAN/EKU, abgelaufenes Zertifikat, fehlendes Clientzertifikat, widerrufener Peer, TLS 1.2/0-RTT und Klartext ablehnen. Keine Anwendungsdaten vor Prüfung. |
| T40 | R03/R05 | DNS-SD-Fälschung, manuelle IP, WLAN ohne Internet, Mobilfunk parallel, GrapheneOS-Netzrecht entziehen, Netzwechsel; nur erlaubte WLAN-Sockets, kein externes DNS/Proxy/Fallback. Paketmitschnitt; Alpha 2 nur LAN, DIRECT gesondert T25. |
| T41 | R08/R15 | Reale zwei WSS-Simulatoren, HB/ACK separat, Linkverlust/ACK-Verlust, Serverneustart, Statusabgleich, Busy; Warnung/Alarm 4/6 s ab letztem gültigem Fortschritt, gemessene Zeiten und unabhängige Zustände. |
| T42 | R06/R08 | Falsche Session/ID/boot_id, doppelte/alte Sequenz, alte ACKs, verspätete Callbacks, unkorrelierter Status, JSON-Duplikate/Übergröße/Rate/Timeout; kein falsches OK, begrenzte Ressourcen und sicherer Close. |
| T43 | R08/R16 | Pixel 9a/GrapheneOS sowie weitere Android-Geräte: reale WLAN-Unterbrechung bei Sperre, 30 min+ und Doze, Energiesparmodus, Netzrecht/FGS, Ton/Vibration, gemessene Fristen. Kein Schluss aus rein lokaler Simulation. |
| T44 | R14/R18 | Simulierte Batterie-/Ereigniswerte, ungültige/veraltete Statusdaten, sichere Schlüsselablage/Import/Backup, keine Geheimnisse in Logs/Assets; unbekannt statt 0, kein echtes READY. |

Spezifikation [NETWORK_SECURITY_ALPHA2.md](NETWORK_SECURITY_ALPHA2.md). Vollständige Abnahmetests bleiben offen.

## Alpha 2 – Abschnitt 1: Softwareteiltests

Bestehende 10 JUnit-Methoden plus 8 Codec- und 11 Sitzungs-Tests (T37/T41/T42/T44-Teilaspekte) im Aufgabenbranch: alle Nachrichtentypen, Duplikate inkl. Unicode-Escape, Rollen/Typen/IDs, Limits, Statuskorrelation, Nonce/boot_id, ACK/HB-Fortschritt, Recovery, Rate-Limit, alte Generation und Auth-Fehler. Keine echte mTLS-, WLAN- oder Gerätetestabnahme. CI-Ergebnis separat am Commit; bisherige Alpha-1-Gerätetests bleiben historische Nachweise.

## Alpha 2 – Abschnitt 2: Labor-PKI und TLS

12 zusätzliche JVM-Testmethoden für T39/T44-Teilaspekte, temporäre keytool-PKI und echte Loopback-TLS-Handshakes (mTLS, TLS-1.2-Verweigerung, fehlende Client-Authentifizierung, falscher Pin). Import-/Manifest-/AES-GCM-/SAN- und Rollenprüfungen. Kein Nachweis für AndroidKeyStore, tatsächliche Python-PKI auf Android, WLAN oder WSS. Manuelle Schritte in [ANDROID_LAB_IDENTITY.md](ANDROID_LAB_IDENTITY.md), vollständige Tests offen. Abschnitt 1 CI laut Nutzer erfolgreich und nach main gemergt.

## Alpha 2 – Abschnitt 3: WSS-Teiltests

9 neue JVM-Testmethoden (T39/T41/T42/T44-Teilaspekte): tatsächlicher Sendefortschritt/frühe ACKs, fehlende Write-Bestätigung, alte gepufferte Frames, IPv4-Validierung, vier echte Python-WSS-Interop-Tests mit temporärer Python-PKI (Status und Recovery, falscher Pin, temporäres HTTP 503 und Widerruf). CI/Release-Workflow mit Simulator-venv; Gerätetests T39–T44 und Ressourcenprüfung bleiben offen. Manuelle Schritte in [ANDROID_NETWORK.md](ANDROID_NETWORK.md). Abschnitt 2 nach main gemergt; kein Nachweis echter Android-KeyStore-/TLS-Provider-Interop allein durch Merge.

Adressspeicherung (T40/T44-Teilaspekte): fünf JVM-Tests für Zuordnung nach Identität/Pin, geänderte Reihenfolge, Ersetzen/Leeren und ungültige Adressen. Manuelle Persistenz-/Neustart-/Löschprüfung siehe [ANDROID_NETWORK.md](ANDROID_NETWORK.md), offen.

### Regression Alarmvibration (T30/T38/T43)

Nutzer meldet fehlende Vibration. AlarmOutput verwendet jetzt VibratorManager ab API 31 und USAGE_ALARM (VibrationAttributes ab API 33, AudioAttributes darunter). Ton/Vibration unabhängig, Fehler sichtbar; eine angenommene Anfrage ist kein physischer Nachweis. JVM-Tests prüfen getrennte Ausgabefehler. Auf Pixel 9a/GrapheneOS Alarmvibration unter Einstellungen → Ton und Vibration → Vibration und Haptik aktivieren, DND/Alarmfilter prüfen. Interne Simulation starten und Testalarm (3 s) mit Display an prüfen; danach verzögerten Ausfall bei gesperrtem Display und echten WSS-Ausfall prüfen. Ton, spürbare Vibration, Benachrichtigung, Diagnose und Stop jeweils erfassen. Mit ausgeschalteter Alarmvibration respektiertes Systemverhalten prüfen, danach wieder aktivieren. Wenn keine Vibration trotz angeforderter Ausgabe: Android-Systemdiagnose, ggf. adb dumpsys vibrator_manager lokal prüfen (keine unredigierten Dumps veröffentlichen). Keine Geräteabnahme.

Zweiter Korrekturversuch: ab API 33 direkt VibratorManager.vibrate(CombinedVibration.createParallel(effect), VibrationAttributes.USAGE_ALARM) mit passenden Attributen; Stop über Manager.cancel(). Unter API 33 bleibt der AudioAttributes-Pfad. Prüfen, ob die App ausdrücklich „Alarmvibration über VibratorManager angefordert (USAGE_ALARM)“ meldet. Bei weiterhin fehlender Ausgabe adb shell dumpsys vibrator_manager direkt nach Testalarm erfassen und Paketname/Usage/Status der letzten Anfrage prüfen. Der zusätzliche JVM-Test prüft die Unterscheidbarkeit der Diagnose, nicht die tatsächliche Android-Ausführung. Keine Freigabe.

### Akkuwarnung und Stromversorgung (T12/T44/T30/T43)

Labor-Schwellen: niedrig bei <=20 %, kritisch bei <=10 %, bei validem Wert >20 % keine Akkuwarnung. Ausdrücklich unbekannter/ungültiger Wert sofort warnen; bei erstmalig fehlendem vollständigem Status 6 s Startfrist, nach zuvor erhaltenem Status Verlust sofort melden. Nach Disconnect oder Statusalter >=30 s keine alten Akku-/Stromdaten. Lade-/Netzstatus unabhängig als ja/nein/unbekannt, Ladezustand unterdrückt keine Akkuwarnung. Akkuhinweise je WSS-Kamera, optisch/Benachrichtigung und lokale Ton-/Vibrationsanforderung beim Warnstufenwechsel bzw. alle 30 s; Verbindungs-/Sensoralarme und Testalarm behalten 2-s-Takt. Kein Akkuwarnpfad für die interne Alpha-1-Simulation (kein gemessener Akku). 8 neue BatteryMonitor-JVM-Tests, ein Snapshot-/Disconnect-Test und ein echter Python-WSS-Interop-Test für Akku-/Power-Wechsel. Gerätemanual: [ANDROID_NETWORK.md](ANDROID_NETWORK.md). Reale Ausgabe und Dauerprüfung offen; Vibrationsfehler weiterhin gemeldet.

## Alpha 2 – Abschnitte 4/5 (Aufgabenbranch)

[ANDROID_LAB_CHECKOUT.md](ANDROID_LAB_CHECKOUT.md) enthält den priorisierten Geräteablauf und die Mess-/Ergebnisvorlage. Drei neue Discovery-Logiktests, vier Diagnose-/Einstellungstests und zwei echte Python-WSS-Interop-Methoden (zwei Server, unabhängiger Fehler/Recovery; abstrahierter Routenverlust). Android NSD, Alarmton/Vibration, Doze, Persistenz und Export sind weiterhin echte Gerätetests. T39–T44 bleiben offen bis dokumentierter Abnahme. T32: 8-h-Laborlauf vorgeschlagen; feste 72-h-Vorgabe entfällt (Nutzerentscheidung 08.12.2026). Keine Gerätestatusänderung durch CI allein.

## Alpha 2 – Integrationshärtung (06.12.2026)

Vier weitere JVM-Methoden: T40 unvollständige Discovery/Netzwechsel ohne Adressübernahme, T41 getrennte ACK-Frist- und Routenwechseldiagnose, T44 Statusalter >=30 s trotz frischem HB/ACK und erneuter korrelierter Status. UI/Diagnosezähler und echte Android-NSD-/Routing-/Doze-Prüfung offen. T36 signierter Labor-Prerelease mit höherem VersionCode vorbereitet, Obtainium als optionaler Abruf; keine Hintergrundupdates. Reale Geräteprüfung, Release und Erhalt von Alpha-2-Identität bei Folgeupdate offen.

## Android-UI – Abnahmekriterien zu APP-R01–APP-R09 (07.12.2026)

Alle folgenden Prüfungen sind offen; Zuordnung über vorhandene Anforderungs-IDs, keine neuen globalen Test-IDs.

| Bezug | Prüfung und Erwartung |
|---|---|
| APP-R01/02 | Genau drei untere Hauptnavigationseinträge; Liste und Raster umschaltbar, keine Fokusansicht oder separate Geräteverwaltung. Mehrere Kinderclients und gleichzeitige Fehler in beiden Ansichten prüfen. |
| APP-R03/04/07, R22/R23 | Kinderclient-Einstellungen aus Detailansicht erreichbar; Kopplung aus App-Einstellungen, Ersteinrichtungsassistent bleibt. Keine ROI-Einstellung im MVP, gesamtes Bild als Erkennungsbereich. Autorisierung, bestätigte Übernahme und BLE-Setup gemäß R22/R23 prüfen. |
| APP-R05 | Sechs Statusfarben gemäß Anforderungsdatei mit Text und Symbol; kritische Fehler bleiben sichtbar; Kontrast in hellen/dunklen Ansichten und TalkBack prüfen. |
| APP-R06 | Ereignisverlauf, Filter nach Gerät/Typ/Zeitraum/Priorität und Ereignisdetails; Löschen, Persistenz und Aufbewahrung gemäß später bestätigten Einstellungen; im MVP keine Medienaufnahmen (T31). |
| APP-R08, T14/T30/T38 | Bewegung und Geräusch bei gesperrtem Display: sofortige Ereignisbenachrichtigung, frisches Kamerabild sofern Plattform und Berechtigungen es erlauben, Zeitbezug und Text-Fallback bei fehlendem Bild. Datenschutz bei gesperrtem Display, Bildalter/Verbindungsverlust, Bildaktualisierung ohne erneuten Signalton, mehrere Kameras, Energiebedarf und unveränderte kritische Alarmierung prüfen. Kein kontinuierliches Video in Standardbenachrichtigung voraussetzen. |
| APP-R09, R18 (zukünftig) | Erst bei gesonderter Umsetzung: Aufzeichnung aus als Standard, korrekte Ereigniszuordnung und Wiedergabe, gleiche Aufbewahrungsdauer, automatische und manuelle Löschung einschließlich verkürzter Frist; Speicherschutz/Backup, Speichergrenzen und Fehlerfälle. Keine Abnahmebedingung der ersten Version. |

Details und offene Umsetzungsvorschläge: [APP_REQUIREMENTS.md](APP_REQUIREMENTS.md). Keine Tests aufgrund dieser Dokumentationsänderung als bestanden gewertet.

09.12.2026 – Ergänzung T30/T34/T37/T38: DEGRADED-Medienfehleralarm erst nach mindestens 1 s durchgehender gültiger Zustandsbeobachtung; FakeClock 999/1000 ms, Rückkehr vor Grenze, Wiederholungsstatus, getrennte Phasen, Reconnect/alte Nachrichten, mehrere Kameras, paralleler kritischer/Link-Alarm, unmittelbare Statusanzeige und tatsächliche Ausgabe im Hintergrund prüfen. Bei unzureichend aktueller Statusübertragung keine erfolgreiche Unterdrückung kurzer Phasen behaupten. Keine neue Test-ID, Umsetzung und Abnahme offen.

## UI und WebRTC-Empfängerbasis (09.12.2026)

Sieben weitere JVM-Methoden (lokale SDP-Validierung H.264/Opus, unvollständiger/unsicherer SDP, Statuspriorität, Ereignisflanken/Isolation/Begrenzung). CI prüft ARM64-native WebRTC-Bibliothek und keine CAMERA/RECORD_AUDIO in APK. APP-R01–07 Labor-UI-Regression (Navigation, Liste/Raster, Detail, Filter, Rotation, Alarmzustände auf allen Seiten), APP-R08 Textbenachrichtigung, R18 keine Medien, native Probe auf Pixel sowie bisherige Abschnitt-5-Gerätetests offen. D10a echte Medieninterop, Authentifizierung/ICE-Routing und R20/21 offen (T26/T27/T28/T30/T31/T33/T35/T39–T44 je nach Umfang). [ANDROID_WEBRTC_LAB.md](ANDROID_WEBRTC_LAB.md). Kein Abnahmenachweis durch lokale SDP-Prüfung.

A3b 10.12.2026: zusätzliche 7 Android-JVM-Methoden (3 Framing/SDP, 2 RTCStats, 2 echte TLS-ALPN-Handshakes) und 3 Python-Profilmethoden, native GStreamer-mTLS-Interop mit temporärer PKI. Geräteprüfung: 15-s-Decode-/Audiofortschritt, ausgewähltes ICE-Paar, Paketmitschnitt, falsche Pins/ALPN/Adresse, Stop/Netzwechsel, Ton und Ressourcen; danach WSS-Regression. Keine Produktabnahme; [ANDROID_A3B_MEDIA_LAB.md](ANDROID_A3B_MEDIA_LAB.md).

09.12.2026 – Regression T30/T38: Kategorie Benachrichtigung, Lautstärke 0, Android-Vibrationsmodus und Benachrichtigungsvibration aktiviert: interne Simulation und WSS starten, Testalarm und tatsächlichen simulierten/Netzfehler bei Display an/aus prüfen (nur Vibration, kein Tonstartfehler). Im laufenden Betrieb zwischen hörbarem Ton und Vibration wechseln; erneute Alarmimpulse passen sich an. Kategorie Alarm/Wecker mit deren Lautstärke 0 ebenfalls prüfen. Ohne Vibrationshardware/Berechtigung und ohne Ton sowie bei vollständig lautlosem Benachrichtigungsmodus bzw. deaktiviertem Status-/Alarmkanal Start ablehnen. Bei hörbarem Ton und fehlendem Vibrator weiterhin Start mit Warnhinweis. DND und deaktivierte Vibrationsintensität nicht umgehen; tatsächliche Ausgabe auf Zielgerät prüfen, Diagnose nicht als physische Bestätigung werten. Keine Änderung der Verbindungs-/Fehlerfristen. WebRTC-Empfangsprobe bleibt unabhängig.

T36/T39/T44 – Update-Persistenz 10.12.2026: bestehende Alpha-4-Identität vor Update prüfen (lokal gespeichert, gleiche öffentliche Fingerprints), Serveradressen/Alarmkategorie und Liste/Raster notieren, Überwachung stoppen, Alpha 5 ohne Deinstallation via Obtainium installieren, gleiche Identität und Einstellungen kontrollieren, WSS-mTLS erneut testen; nach Prozess-/Telefonneustart wiederholen. Keine Neuimporte vor Befund. Bei Fehler genaue redigierte Diagnose, Version/Build und Installationsart festhalten. Emulator-CI mit alter/neuer APK, echter AndroidKeyStore-/AtomicFile-Ablage, Schlüsselbesitz-/Ciphertext-/Adressprüfung und Negativfällen; zwei JVM-Methoden zur Fehlerklassifikation. Gerätetest weiterhin offen.

10.12.2026: Nutzer meldet Importablehnung beim Prüfen der auf dem Pi erzeugten PKI vor Fingerprintdialog; Pi-Zeit synchron, CA gültig, OpenSSL PKCS12-MAC/Entschlüsselung erfolgreich, Python 3.13.5 / cryptography 43.0.0 / OpenSSL 3.5.9, PBES2 AES-256-CBC/PBKDF2 HMAC-SHA256, 20000 Iterationen, MAC SHA256. Kein Nachweis der Ursache; bisherige Simulatorversion cryptography 46.0.4. Alpha 6 vorbereitet: redigierte Importstufen (Dateilesen, CA/Manifest, Container, Schlüssel, Kette, CA-/Client-Pin, CA-/Leaf-Validierung, Schlüsselbesitz) statt Sammelfehler, keine Rohfehler oder Geheimnisse, FLAG_SECURE bleibt. Bestehende Validierung/verschlüsselte Speicherung unverändert, keine automatische Löschung, keine Lockerung von TLS oder Fingerprints. Bei Importfehler Stufencode abschreiben; alter Bestand erhalten. JVM-Negativtests und bisherige Update-/Interop-Regression; Pi-PKI auf Gerät erneut prüfen. Kein Release in diesem Branch.

10.12.2026: Beide API-35-Emulatorläufe 48622585003/48622600715 reproduzieren import43_failed / KEY_ENTRY nach erfolgreichem seed und verify (zweimal). Android-/Python-CI erfolgreich. Original 43.0.0-Container geöffnet, aber kein eindeutiger vom Provider als Schlüssel erkannter Alias. Konkrete Bag-Attribut-Ursache nicht bestätigt; bekannte ältere PKCS12-Serialisierungsberichte pyca/cryptography#11453 und #11927. Neu: child-client/scripts/repack_lab_identity.py verpackt bestehende Identität lokal über OpenSSL 3 (AES-256-CBC/PBKDF2, SHA256-MAC, 20000 Iterationen), Passwort interaktiv, keine Klartext-Schlüsseldatei, neue exklusive 0600-Datei, Vergleich Schlüssel/Zertifikate/CA/Manifest-Pins. Originaldateien und Server-Zulassungen bleiben unverändert. CI prüft ursprüngliches 43-Bundle weiterhin (nur KEY_ENTRY als bekannter Fehler akzeptiert, andere Fehler scheitern; bei erfolgreichem Import Identität vergleichen) und verlangt ausnahmslos gültigen Import des neu verpackten Bundles sowie unveränderte Altidentität und weitere fault-Phase. Keine Lockerung der App-Validierung. Gerätetest und neue CI offen. Zukünftige PKI-Erzeugung separat auf kompatiblen Exportpfad umstellen, falls bestätigt.

10.12.2026 – Nutzerentscheidung: Für A3b kein separates/isoliertes WLAN und kein Verzicht auf Internetzugang voraussetzen. Normales Heim-WLAN; direkte private IPv4-Route und mTLS-/Pin-Prüfungen, UDP-Host-ICE, SDP-/RTCStats-Paarprüfung unverändert. Kein Standardnetz zulässig bei bestätigter WLAN-Route ohne konkurrierenden Mobilfunk; Mobilfunk im Hintergrund zulässig wenn WLAN Standardnetz. Anderes Standardnetz, VPN, Ethernet, weitere Internet-Netze und unbekannte konkurrierende Capabilities bleiben vorläufig gesperrt. Keine Garantie vollständiger nativer Socketbindung, keine echten Medien im Labor, kein externer ICE-Server. Netzwechsel abbrechen; vor echter Medienfreigabe getrennte Sicherheitsprüfung. Alpha 6, PR #49; Ursache des bisherigen A3b-Fehlers weiterhin nicht sicher nachgewiesen. Geräteprüfung offen.

10.12.2026: Nutzer meldet Alpha 6 A3b-Vorbereitung [WIFI_SELECTION], kein VPN aktiv. Fehler entsteht in gemeinsamer WLAN-Auswahl vor Route/TLS; Ursache auf Gerät offen. Bisher exakt ein WIFI/NOT_VPN-Kandidat aus getAllNetworks nötig. Alpha 7 bevorzugt direkt gemeldetes Standard-WLAN mit bestätigten Capabilities, unabhängig von separater Enumeration; wenn Standardnetz nicht WLAN, nur eindeutiger zulässiger Kandidat. Aktives VPN, unbekannte Standardnetz-Capabilities, fehlende Berechtigung und mehrdeutige Auswahl weiterhin ablehnen; kein Default-Socket-Fallback. A3b-Meldungen WIFI_PERMISSION/WIFI_NONE/WIFI_MULTIPLE/WIFI_CAPABILITIES/VPN unterscheiden. GrapheneOS kann bei gesperrter Netzwerkberechtigung Netzwerk als nicht verfügbar melden; WIFI_NONE beweist keine konkrete Berechtigungsursache. Unveränderte direkte Routen-, Socket-, konkurrierende Netz-, SDP-/RTCStats- und TLS-Prüfung; normales Heim-WLAN weiterhin unterstützt, kein separates Netz. Shared NetworkSelector betrifft auch WSS und Discovery, Regression erforderlich. Reine Kotlin-Auswahltests einschließlich Standard-WLAN trotz mehrerer Kandidaten und fail-closed Fälle. Keine PKI-/Pi-Änderung. CI und Geräteprüfung offen; kein Release.
