# Konfiguration, Bluetooth-Provisionierung und Captive Portal

Stand 07.12.2026 – R22/R23 und grundlegendes Umsetzungskonzept durch Nutzer beschlossen; Detailentwurf, Implementierung und Abnahme offen. R24 ist als spätere Erweiterung zurückgestellt, nicht Bestandteil des aktuellen Pflicht- oder Abnahmeumfangs.

## R22 – Gemeinsamer Configuration Manager

Im babycam-core eine einzige Schnittstelle für erlaubte Benutzereinstellungen (Gerätename, Bewegung (ROI-Konfiguration für Android-MVP gemäß APP-R07 zurückgestellt), VOX, Nachlauf, Nachtsicht innerhalb sicherer Grenzen, Netzwerkprofile). Hardware-Pins, Schlüssel und Schutzgrenzen nicht frei veränderbar. Rollen Monitor/Administrator als Vorschlag, mindestens ein berechtigter Elternclient. get_config liefert redigierte Werte/Revision; set_config mit erwarteter Revision und Anfrage-ID verhindert verlorene Updates. Validierung, atomare Speicherung, bestätigte wirksame Übernahme, Fehler/Rollback und Änderungsnachricht an berechtigte Peers. WLAN-Wechsel mit separatem Staging, Prüfung und Commit; altes Profil erhalten, bei Timeout zurück, BLE bleibt für Recovery verfügbar. Lokales Netz ohne Internet gilt nicht pauschal als Fehler. Warnungen bei tatsächlicher Unterbrechung nicht unterdrücken. R21: gleichzeitige Konfigurationskonflikte prüfen.

## R23 – BLE-Setup

Pi Zero 2 W hat Bluetooth 4.2/BLE und 2,4 GHz WLAN integriert. BlueZ D-Bus GATT-Server und LE-Advertising im Kinderclient; Elternclient BlueZ/GATT-Client (z.B. Bleak prüfen), Android BluetoothGatt und versionsgerechte Berechtigungen. Keine Medien über BLE. Module: provisioning, config_manager, ble_transport, wifi_manager. Kein zweiter Konfigurationsspeicher. GATT-Nachrichten begrenzen und fragmentieren, MTU und Timeouts prüfen.

Beschlossen: vorhandene Pairing-Taste ab 8 s beim Loslassen aktiviert Setup; 3 bis unter 8 s bleibt Pairing, beide 15 s Reset hat Vorrang. 120 s Fenster zum Verbindungsaufbau, authentifizierte Setup-Sitzung maximal 10 min, LED-Status ohne Alarmunterdrückung. Nur eine administrative Setup-Sitzung gleichzeitig. Bereits gekoppelte Peer-Identität prüfen; Erstkopplung über physisches Fenster plus vorhandenen QR-/Geräteschlüssel/Geheimnis mit etabliertem geprüftem Authentifizierungsprotokoll. Kein Vertrauen in Bluetooth-Namen/MAC oder Just Works allein. Transport-/Sicherheitsauswahl (z.B. authentifizierter TLS-Kanal über zuverlässige BLE-Byte-Strecke) im Spike prüfen, kein eigener Kryptoprimitiv-Entwurf.

Ablauf: physische Aktivierung, Scan, Authentifizierung, vom Kinderclient ausgeführter WLAN-Scan, Profil auswählen, Zugangsdaten verschlüsselt write-only übergeben, NetworkManager-D-Bus verbindet, IP-/Peer-Verbindungsstatus zurückmelden, bestätigen oder zurückrollen. BLE-Session beenden/Advertising stoppen. Kein Cloudbedarf. Bestehende WLAN-Medien möglichst weiterführen; Funkkoexistenz messen, Netzwerkwechsel kann Überwachung unterbrechen und muss angezeigt werden.

## R24 – Captive Portal (zurückgestellt)

Die folgenden Varianten werden ausschließlich als Entwurf für eine spätere Erweiterung aufbewahrt. Kein Portal-Spike, Browser, Proxy, CAPPORT-Workflow oder Portal-Abnahme in der aktuellen Entwicklungsphase. Erst nach erneuter Nutzerfreigabe einplanen. Normale WLAN-Einrichtung, Profil-Rollback und lokale Überwachung ohne Internet bleiben Teil von R22/R23 bzw. R03/R05/R08.

WLAN-Verbindung und Portal-Freigabe sind unterschiedliche Zustände. NetworkManager CheckConnectivity und CAPPORT (RFC 8910/8908, soweit vorhanden) als Hinweise; Zustände PORTAL_REQUIRED, LIMITED, INTERNET_AVAILABLE getrennt vom lokalen Peer-Status. Connectivity-Checks nur im geeigneten Modus mit dokumentiertem Ziel; LOCAL_ONLY ohne externe Kontakte. Portalanmeldung ist nicht standardisiert; ein Telefonlogin schaltet häufig nur das Telefon frei (IP/MAC/Sitzungsbindung). Eine Portal-URL auf dem Telefon zu öffnen oder Cookies zu kopieren genügt nicht generell.

### Varianten

A – erlaubter privater Reiserouter als sofortiger praktischer Fallback: Router verbindet sich mit Hotel-WLAN, Nutzer meldet den Router über dessen vorgesehenen Portal-Workflow an, Babyfon-Geräte nutzen sein privates WLAN. Lokaler Betrieb ohne externen Server möglich; Betreiberbedingungen beachten. Zusätzliche Hardware, keine alleinige Lösung für integriertes R24.

B – integrierter Login aus Netzwerkperspektive des Kinderclients (bevorzugter Machbarkeits-Spike): temporärer isolierter Browserprozess auf Kinderclient, der Portal-Seite einschließlich Redirects, JS/Cookies und Nutzerinteraktion im eigenen Netzkontext ausführt. Authentifizierte lokale Fernbedienung über erreichbares WLAN; bei Client Isolation BLE als unabhängiger langsamer Steuer-/Bildkanal prüfen, alternativ zeitweilig zusätzlicher privater Management-Uplink (z.B. zweites WLAN-Modul, falls nötig und freigegeben). Nur Portalbrowser, kein allgemeiner Fernzugriff; kein offener Proxy. Browserprofil flüchtig, keine Schlüssel/Dateien/IPC, keine Zertifikatsausnahmen, keine Speicherung von Zugangsdaten. CPU/RAM und BLE-Durchsatz auf Pi Zero 2 W messen; ggf. browserseitiger Ansatz C. Während Einrichtung keine unbemerkte Überwachungslücke.

C – auf Elternclient/Android gerenderter Browser über temporären authentifizierten, streng eingeschränkten Netztransport durch den Kinderclient (z.B. dedizierter Browserkontext und expliziter Proxy mit DNS-/TLS-/Redirect-/Cookie-/Isolation-Prüfung). Portal muss den ausgehenden Kinderclient sehen; TLS Ende-zu-Ende zwischen Browser und Portal erhalten, kein MITM und kein frei erreichbarer Proxy. BLE als Transport für vollständige Webseiten wahrscheinlich langsam; keine Android-Systemproxy-Fähigkeit voraussetzen. Eignung für komplexe Seiten und Portal-Zielbeschränkung im Spike prüfen; nicht beschlossen.

D – Betreiberfreigabe für Headless-/IoT-Gerät oder Voucher sofern angeboten; keine MAC-Imitation oder Umgehung. DIRECT als offline-Alternative, wenn Portal nicht nutzbar. Separat prüfen, ob Elternclient selbst Portal-Login benötigt und ob Client Isolation TURN erfordert. Relay hilft erst bei erreichbarem Internet, nicht beim Login selbst.

Empfehlung für eine spätere Wiederaufnahme: A/D als erlaubte Fallbacks dokumentieren, B/C im Labor vergleichen (einfache Nutzungsbedingungen, Voucher, HTTPS und JS, Gerätebindung, Ablauf, Isolation). Kein universelles Auto-Login versprechen. R24 erst nach integrierter unterstützter Portal-Anmeldung abnehmen. Keine zusätzliche Hardware oder Browsertechnik verbindlich entschieden.

## Referenzen

- Raspberry Pi Zero: https://www.raspberrypi.com/documentation/computers/zero.html
- NetworkManager: https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/nmcli.html
- Android Bluetooth-Berechtigungen: https://developer.android.com/develop/connectivity/bluetooth/bt-permissions
- Bluetooth Security Manager: https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core-61/out/en/host/security-manager-specification.html
- CAPPORT: https://www.rfc-editor.org/rfc/rfc8910.html und https://www.rfc-editor.org/rfc/rfc8908.html
- Beispiel Reiserouter-Portal: https://docs.gl-inet.com/router/en/4/faq/connect_to_a_hotspot_with_captive_portal/

Keine Implementierung, kein Hardwaretest, keine Produktfreigabe.
