# Android Alpha 2 – Abschnitt 3: WSS-Netzwerkbetrieb

Für reale Kinderclients ab Android 0.2.0 gilt das getrennte [I4.2-Laborprofil](I4.md). Der folgende Ablauf beschreibt den Simulator.

Stand 03.12.2026 | Laborprofil babycam.lab v1 | D19 weiterhin Entwurf, Teilimplementierung im Aufgabenbranch. Kein Produktivbetrieb, keine Medien.

## Start mit dem vorhandenen Python-Simulator

1. Simulator und Labor-PKI nach [simulator/README](../simulator/README.md) einrichten. Je Serverinstanz eigenes Zertifikat/ID und eigener Port (z. B. 8443, 8444); beide können auf derselben LAN-IP laufen.
2. Auf Android die drei Dateien aus genau einem client-Verzeichnis importieren, Fingerprints unabhängig abgleichen (siehe [ANDROID_LAB_IDENTITY](ANDROID_LAB_IDENTITY.md)). Keine APK-Signierschlüssel oder Server-/CA-Privatschlüssel übertragen.
3. Smartphone mit dem vorgesehenen WLAN verbinden. Auf GrapheneOS die Netzwerkberechtigung der App zulassen. Aktives VPN, mehrdeutiges WLAN, nicht lokale Route oder ungültige Adresse werden abgelehnt; kein Versuch einer VPN-Umgehung. Kein Internet notwendig.
4. App → **WSS-Labortest / Geräte suchen**. Für jeden zu überwachenden provisionierten Server dessen numerische lokale IPv4-Adresse eingeben; Port und Identität stammen aus peers.json. Leere Felder sind ausdrücklich nicht überwacht. Mindestens einen und höchstens vier Server auswählen. Adressen bleiben nach Starten oder Speichern lokal erhalten und werden beim nächsten Öffnen vorausgefüllt. Abbrechen übernimmt keine Änderungen. Leere Felder werden beim Speichern entfernt; mit Speichern können auch alle Einträge gelöscht werden. Gleiche IP bei unterschiedlichen Serverports ist zulässig.
5. Nach mTLS, Upgrade, Hello, korreliertem Status und gültigem HB/ACK erscheint SIMULIERT: Testnachrichten OK. WSS bezeichnet eine echte verschlüsselte Netzwerkverbindung, nicht echte Kameradaten. Akku und Ereignisse sind simuliert. Alarm bei Verbindungs-/Sensorfehlern, automatische Wiederverbindung nach temporären Störungen. Bei Authentifizierungsfehlern keine blinde Wiederholung; Konfiguration prüfen, Test stoppen und neu starten. Zertifikatsverwaltung nur bei gestoppter Überwachung.
6. Interne Simulation bleibt separat und benötigt keine Laboridentität. Testalarm auch ohne Netz möglich. Störungen des externen Simulators werden an dessen lokaler Konsole ausgelöst, nicht über ungesicherte Netzwerkkommandos.

## Implementierung

- Java-WebSocket 1.6.0 (MIT) als RFC-6455-Engine, SLF4J-NOP ohne Payload-/TLS-Geheimnislogs. Kein selbst implementierter Kryptostack. WebSocketImpl/Draft_6455 auf einem zuvor vollständig authentifizierten SSLSocket; eigener Socket-I/O-Lebenszyklus, keine Bibliotheks-URL-Auflösung oder Proxy-Nutzung. TLS-Kontext je Versuch neu; exakter synthetischer DNS-SAN bleibt SNI/Host/HTTPS-Prüfidentität. Kein DNS-Lookup, keine HTTP-Weiterleitung, kein TLS-Downgrade, keine 0-RTT-API, keine Kompression. Upgrade nur auf /lab/v1 und exakt babycam.lab.v1. HTTP 409/503 vorübergehend, andere ungültige Upgrade-Status/Protokollwahl und TLS-Authentifizierungsfehler blockieren; 403 nach serverseitigem Widerruf erfordert Korrektur. Keine JSON-Nutzdaten vor Open.
- NetworkSelector: eindeutiges WLAN-Network (auch ohne Internet/VALIDATED), kein aktiver Default-VPN, numerische RFC1918-/IPv4-Link-local-Adresse, spezifische on-link-Route auf WLAN-Interface, keine Gateway-/Default-Route, keine eigene/Netz-/Broadcast-Adresse. Network.socketFactory ohne Prozessbindung. WLAN-/Routenänderung im Watchdog alle 500 ms prüfen, Socket schließen und neuen Versuch anstoßen; Wi-Fi-onAvailable-Callback beschleunigt anstehende Wiederverbindung. Bei Mehrdeutigkeit oder nicht zulässiger Route keine Verbindung. IPv6, Auswahl unter mehreren WLANs und produktive Geräteverwaltung bleiben offen; Abschnitt 4 ergänzt begrenzte DNS-SD-Suche ab API 33. Keine Zusicherung einer sicheren Route ohne reale Paketmitschnitte.
- WebSocketTransport: Reader/Writer/Watchdog getrennt, auf dem Service-Looper keine blockierenden Socket-Writes. Gemeinsame Gesamtfrist von 5 s für TCP/TLS/Upgrade (strenger als einzelne 5-s-Phasen), 2 s für wartenden/blockierten Sendepfad, Abbruch des Rohsockets bei Fristverletzung. Max. 8 ausstehende Anwendungsnachrichten inkl. laufendem Write, begrenzte Engine-Ausgabe (8 Frames) und Empfangsqueue (32 Events), 16 KiB je Nachricht einschließlich Fragmente, zusätzliche max. 128 Fragmente je Nachricht. Rate 8 Nachrichten/s, Burst 16 in beide Richtungen. Handshake-Limit 16 KiB. Close-Frame wenn freier Sendepfad; bei blockiertem/defektem Transport kann nur TCP/TLS-Abbruch erfolgen. Keine unendlichen Warteschlangen. Ressourcen-/Lastmessung noch offen.
- SessionSupervisor: Zeitstempel bei tatsächlichem Empfang und Write/Flush auf monotoner Uhr, ACK nur bei nachgewiesenem Sendefortschritt. Früher eingetroffenes ACK erst nach Write-Bestätigung und nur innerhalb des Sendefensters annehmen; alte gepufferte Frames ab 4 s ablehnen, Generationenfilter. Heartbeat 2 s, Warnung 4 s, Alarm 6 s bleiben. Auth-/Versionsfehler blockieren. Link-/Status-/Sensoralarm bleibt bis frischer gültiger Sitzung bzw. Wiederherstellung. Ping/Pong ersetzt keinen Anwendungs-ACK. Keine Änderung des Wire-Vertrags.
- RemoteCamera/MonitoringService: pro ausgewähltem Testserver eigener Transport und Supervisor, 250-ms-Tick, Foreground Service Typ connectedDevice für Netzwerkmodus, specialUse weiterhin nur Offline-Simulation (ab API 34). INTERNET, ACCESS_NETWORK_STATE, CHANGE_NETWORK_STATE (FGS-Voraussetzung), FOREGROUND_SERVICE_CONNECTED_DEVICE. Kein Mikrofon-/Kamera-/Standortrecht. Kein automatischer Start nach Prozessverlust. targetSdk 35 unverändert. OS-/GrapheneOS-Netzrechte und zukünftige ACCESS_LOCAL_NETWORK-Regeln bei SDK-Wechsel prüfen.
- UI: getrennte Startschaltflächen, manuelle IP-Eingabe für provisionierte Server, Ausblenden interner Störschalter im WSS-Modus, Anzeige simulierter Akku-/Bewegungs-/Geräuschwerte. Kein Livebild oder Medien-RTP. UI weiter native Views, Abschnitt 4 ergänzt mDNS, Alarmkategorie und Diagnoseexport; Compose später.

Referenzen: https://github.com/TooTallNate/Java-WebSocket/tree/v1.6.0 ; https://developer.android.com/develop/background-work/services/fgs/service-types ; https://developer.android.com/reference/android/net/Network ; https://developer.android.com/privacy-and-security/local-network-permission .

## Lokale Adressspeicherung

ServerAddressStore speichert ausschließlich numerische Adresshinweise in app-privaten SharedPreferences (Backup für die Labor-App deaktiviert). Zuordnung an CA-Fingerprint, Client-ID/Pin und Server-ID/Pin, nicht Listenposition. Port und Vertrauensdaten kommen stets aus dem aktuellen validierten Manifest. Bei geänderten Pins oder nicht mehr zugelassenen Servern keine automatische Übernahme; bei explizitem Löschen der Laboridentität werden auch die Adressen gelöscht. Speichern/Starten ersetzt die gesamte Auswahl, Abbrechen belässt sie. Kein automatischer Teststart nach App- oder Telefonneustart, keine Änderung an TLS-, WLAN- oder Routingprüfungen. Keine Adresslogs zusätzlich. Fünf JVM-Tests prüfen die Zuordnungs-/Validierungslogik; echte SharedPreferences-Persistenz auf Android manuell prüfen.

## Automatisierte Tests

Vorhandene 41 JVM-Testmethoden aus Abschnitt 1/2, plus 9 neue Methoden: vier Sendebestätigungs-/Puffergrenztests, numerische IP-Validierung, vier Interop-Tests mit echter Python-Gegenstelle und temporärer Python-generierter PKI (mTLS/Hello/HB/Status/ACK-Verlust/Recovery, falscher Server-Pin, temporäres HTTP 503 und Widerruf). Android-CI und Release-Workflow installieren für Interop die bereits gepinnten Simulator-Abhängigkeiten in eine temporäre venv; CI wird auch bei Simulatoränderungen ausgelöst. Lokal ohne BABYCAM_TEST_PYTHON/BABYCAM_TEST_SIMULATOR werden die Python-Interop-Methoden übersprungen; CI setzt beide. Keine realen Schlüssel oder Test-PKI als Build-Artefakt. Ergebnisse am jeweiligen CI-Commit prüfen; JVM-Loopback ist keine WLAN- oder Android-Provider-Abnahme.

## Manuelle Tests (T39–T44, offen)

- Debug-APK aus erfolgreichem CI-Lauf; getrennte App-ID .debug, daher Laboridentität neu importieren. Wechselnder Debug-Signierschlüssel kann eine Deinstallation eines alten Debug-Builds erfordern; veröffentlichte alpha.1 nicht entfernen.
- Adressspeicherung: zwei Server eingeben, starten und stoppen, Dialog erneut öffnen, App vollständig schließen und Telefon neu starten; Felder müssen passend zur Server-ID vorausgefüllt sein. Adresse ändern, ein Feld leeren, speichern, Abbrechen ohne Änderung prüfen; alle Felder leeren und Speichern, Zertifikatslöschung/Neuimport prüfen. Ungültige IP darf nicht gespeichert werden. Kein automatischer WSS-Start.
- Pixel 9a/GrapheneOS: tatsächliche PKI importieren, Netzwerkberechtigung prüfen; 1 und 2 Simulatoren verbinden. Akku 76 %, Bewegung/Schall und Sensorfehler per lab.ctl ändern. Interne Simulation als Regression separat testen.
- Server no-ack, mute, disconnect, normal, restart; WLAN aus/ein; Warnung/Alarm relativ zum letzten gültigen HB/ACK messen. Prüfen, dass ein ausgefallener Server andere Sitzungen nicht beeinträchtigt. Nach Reconnect frischer Status; alte Akkuwerte nicht als aktuell.
- Falscher Server-Pin, fremde CA, Server-ID, Widerruf/403; keine Hello-/Statusdaten, kein stiller Retry bei Auth-Fehler. Abweichende PKI nicht durch Abschalten der Prüfungen beheben.
- WLAN ohne Internet, Mobilfunk parallel, VPN aktiv, öffentliche IP/manuelle fremde Subnetze, GrapheneOS-Netzrecht entziehen; Paketmitschnitt: nur lokaler WSS-Pfad, keine DNS-/Proxy-/Mobilfunkdaten. Verweigerung/OS-Prozesskill sichtbar dokumentieren; kein garantierter Alarm bei beendetem Prozess.
- Ausfall nach mindestens 30 min per Simulator after 1800 disconnect vor Displaysperre planen, Alarmzeit, Ton/Vibration, Energiesparmodus und Doze separat prüfen. Kein unbeaufsichtigter Daueralarm. Stop entfernt Sitzungen und Benachrichtigung.
- Abnahme erst nach dokumentierten Geräte-/Paketmitschnitt-/Sicherheits- und Dauerprüfungen. Kein neuer Release, App-Version bleibt alpha.1 bis integrierter Alpha-2-Veröffentlichung.

Alarmvibration: USAGE_ALARM und getrennte Fehlerdiagnose für Ton/Vibration in Abschnitt 3 ergänzt. Systemvibrationseinstellungen werden respektiert; keine Umgehung von DND. Testschritte in [Android-Testplan](ANDROID_TESTPLAN.md) (T30/T38/T43). Erfolg der Anforderung ist kein Nachweis der Hardwareausgabe.

Zweiter Vibrations-Korrekturversuch: ab API 33 direkter VibratorManager-Aufruf mit CombinedVibration und Alarmattributen; Diagnose unterscheidet Manager- und Kompatibilitätspfad. Physische Ausgabe weiterhin nicht bestätigt.

## Akkuwarnung und externe Stromversorgung

Jede externe WSS-Testkamera zeigt Prozentwert (simuliert), externe Stromversorgung und Laden getrennt (ja/nein/unbekannt). Grenzwerte im Labor: <=20 % niedrig, <=10 % kritisch, >20 % keine Warnung. Auch bei Ladebetrieb gilt die Warnung. Ein ausdrücklich unbekannter Wert warnt sofort, erstmalig fehlender Status nach 6 s, Verlust eines bereits vorhandenen Status sofort; bei 30 s Statusalter werden Werte durch die Sitzungslogik verworfen. Keine 0 % als Ersatz und kein alter Ladestatus nach Disconnect. Akkuwarnung in Kameraübersicht, Testprotokoll und Benachrichtigung; Ton-/Vibrationsanforderung beim Warnstufenwechsel und alle 30 s, Verbindungs-/Sensoralarme weiterhin alle 2 s und mit Vorrang. Schwellen und Wiederholungszeit sind Labor-Entwurfswerte, keine validierte Hardware-Restlaufzeit. Interne Simulation bleibt unverändert ohne Akkumessung.

Manuelle Tests mit laufendem WSS-Labortest (Beispiel Docker-Projekt babycam1; aus Simulator-Verzeichnis):

```sh
docker compose -p babycam1 exec simulator python -m lab.ctl battery 20
docker compose -p babycam1 exec simulator python -m lab.ctl power charging
docker compose -p babycam1 exec simulator python -m lab.ctl battery 10
docker compose -p babycam1 exec simulator python -m lab.ctl power external
docker compose -p babycam1 exec simulator python -m lab.ctl battery unknown
docker compose -p babycam1 exec simulator python -m lab.ctl power unknown
docker compose -p babycam1 exec simulator python -m lab.ctl battery 80
docker compose -p babycam1 exec simulator python -m lab.ctl power battery
```

Nach jeder Änderung Anzeige und Warnung kontrollieren; Wiederholung bei gesperrtem Display, zwei Kameras und gleichzeitigem Linkalarm. Nach 80 % Akkuwarnung aus; Lade-/Netzstatus bleiben eigenständig. Disconnect muss Werte unbekannt zeigen. Vibration auf Pixel 9a weiterhin negativ gemeldet; keine erfolgreiche physische Ausgabe unterstellen, Ton und Anzeige separat testen.

## Abschnitt 4/5: Discovery, Ausgabe und Diagnose

Sichtbare 10-s-DNS-SD-Suche mit Android NsdManager ab API 33 auf eindeutigem WLAN, höchstens 24 Dienstnamen, serielle Auflösung; TXT id/profile/version/model und Port mit Provisionierung vergleichen, nur lokale IPv4/on-link. Mehrdeutige Adressen nicht vorschlagen; fremde/unpassende Fundstellen lediglich zählen. Nutzer übernimmt Hinweise ausdrücklich, speichert oder startet; keine Vertrauensänderung, kein Auto-Start, keine laufende Re-Discovery bei Netzwechsel. Auf API 29–32 manuelle IP. Discovery-Ende/Abbruch bei Dialogende; bereits gestartete alte Resolve-Callbacks ignorieren. mTLS weiterhin Pflicht. Kein neuer Netzwerkmodus.

Ausgabekategorie standardmäßig Benachrichtigung (STREAM_NOTIFICATION / USAGE_NOTIFICATION), optional Alarm/Wecker (STREAM_ALARM / USAGE_ALARM); lokale Einstellung, nur bei gestopptem Test änderbar. TonGenerator weiterhin separater Ausgabepfad; Notification-Kanal bleibt stumm zur Vermeidung doppelter Töne. System-/Kanal-/DND-Verhalten real testen, keine Umgehung. Unveränderte 2-/30-s-Wiederholungen. Der bisherige Wecker-Vibrationstest war nach Aktivieren der Systemeinstellung erfolgreich; neuer Pfad offen.

Diagnose: flüchtige 4096 Einträge, maximal 512 Zeichen/Eintrag, relative Millisekundenzeit, Verwerfungszähler, Stichproben alle 60 s (Telefonakku, Prozess-CPU-Zeit, Native Heap, HB-/ACK-Alter, Tick-Lücke). Native Heap ist nicht Gesamt-RAM, CPU-Zeit kein Prozentwert. Export als Text per ausdrücklicher Android-Dateiauswahl, kein Upload, kein Mitschnitt/Medien, keine Adressen/UUIDs/Schlüssel/Nachrichteninhalte. Export vor Prozessende/neuem Test; nach normalem Stop bleibt letzter Snapshot im RAM. Build-Revision aus CI in App und Export. Verzögerte interne Störung: 15 s, 1/5/30 min, 8 h; WSS-Verzögerung weiterhin am Simulator. Siehe [Gerätetestablauf](ANDROID_LAB_CHECKOUT.md).

Abschnitt 4/5 Härtung: unvollständige mDNS-Auflösung (Timeout, Resolve-Fehler, Dienstlimit überschritten) liefert keine Adressvorschläge; Route nach Suchende und bei Übernahme erneut prüfen. Keine Hintergrund-Discovery. Je Kamera Sitzungsversuche/Abbrüche und letzte technische Abbruchkategorie in UI und redigiertem Journal; keine Änderung von HB/ACK-Fristen, Authentifizierung oder Wire. Android-Gerätetests offen.
