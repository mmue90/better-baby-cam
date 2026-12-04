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
| T32 | R08/R12/R16 | 72 h Dauerlauf und 8 h Nachtprofil, Display aus, zwei Kameras; Akkuverbrauch, RAM, CPU, Temperatur, Wiederverbindungen, Alarmzeiten protokollieren. |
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

[ANDROID_LAB_CHECKOUT.md](ANDROID_LAB_CHECKOUT.md) enthält den priorisierten Geräteablauf und die Mess-/Ergebnisvorlage. Drei neue Discovery-Logiktests, vier Diagnose-/Einstellungstests und zwei echte Python-WSS-Interop-Methoden (zwei Server, unabhängiger Fehler/Recovery; abstrahierter Routenverlust). Android NSD, Alarmton/Vibration, Doze, Persistenz und Export sind weiterhin echte Gerätetests. T39–T44 bleiben offen bis dokumentierter Abnahme. T32: 8-h-Laborlauf vorgeschlagen, vollständiger 72-h-Produktlauf später. Keine Gerätestatusänderung durch CI allein.

T36 Debug-Update: Nutzer meldet fehlgeschlagenes Update mit gewöhnlichem CI-Debug-Artefakt und notwendige Neuinstallation. Wechselnde CI-Signatur als wahrscheinliche Ursache; keine konkrete Installer-Fehlermeldung. Neuer manueller main-Workflow mit separatem dauerhaftem Debug-Schlüssel, Fingerprint-Prüfung, monotonem Debug-VersionCode und CI-Signier-Smoke-Test mit Wegwerfschlüssel. Zwei aufeinanderfolgende signierte Debug-APKs auf Pixel installieren, Identität/IP/Alarmkategorie erhalten prüfen. Echter Signierworkflow und Gerätetest offen. [Anleitung](ANDROID_DEBUG_SIGNING.md).
