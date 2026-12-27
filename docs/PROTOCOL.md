# Kommunikationsprotokoll v1 -- Entwurf

### I4.6.9 – unverändertes Laborformat

Die App bestätigt ein neues Fenster nach erneuter Pfadprüfung ohne feste
Wartepause. Beim Pi stammen Transport- und Ereignisprüfung je Poll aus
derselben Version des Sitzungsnachweises. Keine Änderung der Fristen.

## I4.6 – freiwilliges lokales Laborprofil

Beide Seiten wählen ausdrücklich mTLS mit ALPN `babycam-event-lab/2`.
Kein Versionsrückfall. Der Empfänger sendet die kanonische UUID der aktuellen
Steuerungssitzung als 36 ASCII-Bytes. Der Pi prüft Zertifikatsidentität,
konfigurierte Gegenstelle und aktuellen Steuerungsnachweis. Offer, Answer und
ready60 übernehmen das bisherige Framing. Hier bezeichnet ready60 nur den
erfolgreichen Verbindungsaufbau. Es gibt keine feste 60-s-Laufzeit.

Danach alternierend in Netzwerkbytefolge, ohne Zeilentrenner.

| Richtung | Felder |
|---|---|
| Android → Pi | uint32 zuletzt gesehenes Fenster, initial 0 |
| Pi → Android | uint32 Versuch, uint32 Fenster, uint8 Einlieferung (Bit 0 Video, Bit 1 Audio) |

Fenster 0 sperrt beide Spuren. Der Pi erhöht die Nummer je neuer Freigabe
innerhalb der Verbindung. Erst die Rückbestätigung des aktuellen Fensters
setzt die Untergrenze der Aufnahmezeit. Bits belegen keine Zustellung.
Der Pi wartet höchstens 1,5 s auf eine vollständige Bestätigung, Android
mit 1 s Lese-Timeout auf Antwort. Bei Verlust authentifiziert neu aufbauen.
Die Steuerung bleibt separat. Keine Sitzungs-UUID in den Diagnosebericht.

mDNS \_babycam.\_tcp.local., TCP 8443 TLS; TXT id, protocol, model ohne Geheimnisse. WSS extern TCP 443; TURN UDP/TCP 3478, TLS 5349 oder 443. ICE dynamische Ports. Lokaler Versuch 5 s, Retry 1--15 s mit Jitter. LOCAL_ONLY ohne externe Kontakte; AUTO mit explizit eingerichtetem Relay; DIRECT mit gesichertem AP.

## Nachrichten

JSON UTF-8, version=1, type, session_id; Befehle request_id, Antworten request_id und ok/error. Schema, maximale Größe und Rate noch festzulegen. control zuverlässig/geordnet; heartbeat ungeordnet, maxRetransmits=0. Beispielpayloads (Sitzungshülle ergänzt die Implementierung):

``` json
{"type":"heartbeat","version":1,"sequence":1521,"boot_id":"example","uptime_ms":3042000,"state":"monitoring","health":{"camera":true,"microphone":true,"motion_detector":true,"sound_detector":true,"last_frame_age_ms":38,"last_audio_age_ms":12}}
{"type":"heartbeat_ack","sequence":1521,"ready":true}
{"type":"status","battery":{"percent":76,"voltage":3.89,"external_power":false,"charging":false,"remaining_minutes":420,"measurement_valid":true},"network":{"mode":"lan","rssi_dbm":-62},"camera":{"state":"monitoring","resolution":[1920,1080],"fps":25,"night_vision":true}}
{"type":"event","event_id":827,"motion":true,"sound":false,"motion_score":0.028,"sound_level_dbfs":-48.2,"stream_requested":true}
```

Heartbeat beidseitig alle 2 s; nur frische, zur Sitzung gehörige Sequenzen/ACKs zählen; lokale monotone Empfangszeit. Warnung 4 s, Alarm 6 s. Status alle 10 s und bei Änderung; unbekannte Messwerte null, Gültigkeit separat. Ereignis vor Medienstart; Zustandsabgleich nach Reconnect. Kein eingefrorenes Bild als Livebild anzeigen.

Befehle: start_live, stop_live, get_status, get_config, set_config, set_motion_roi, set_night_mode, revoke_peer, reboot. Rollenprüfung, Eingabevalidierung, idempotente Wiederholungen, Live-Lease 120 s. Hardwareparameter nicht über normale Fernsteuerung änderbar. H.264 RTP 90 kHz, dynamischer PT, packetization-mode 1, SPS/PPS bei IDR; Opus 48 kHz mono. SDP aushandeln; Signaturen und Replay-Schutz siehe SECURITY.md. Noch keine verbindliche Wire-Spezifikation oder Implementierung.

## Android-Integration (Vorschläge, keine Wire-Änderung)

Android verwendet v1 gemeinsam mit Elternclient. O11 muss Busy/Viewer-Konflikt, vollständigen Status-Snapshot nach Reconnect, Event-Deduplizierung (boot_id/event_id), beidseitigen ACK-Fortschritt, Start-/Stop-Live und Lease-Erneuerung sowie Schema-/Rate-Grenzen spezifizieren. DIRECT-Kinderclient-AP benötigt Provisionierung; Relay-Rendezvous O06. Keine zusätzlichen Nachrichtentypen verbindlich eingeführt. Siehe [Android-Konzept](ANDROID_CLIENT.md).

## Laborprofil Alpha 2 (D19, vorgeschlagen)

[NETWORK_SECURITY_ALPHA2.md](NETWORK_SECURITY_ALPHA2.md) definiert den separaten WSS-/mTLS-Laborvertrag babycam.lab v1: Discovery, TLS-Identitäten, Hello, HB/ACK, Status, Limits, Wiederverbindung und Simulatoranforderungen. Kein Produkt-Wire-Format und kein Ersatz für das lokale IPC; bestehender WebRTC-Entwurf bleibt unverändert. Produkt-Pairing und signiertes Signaling benötigen weiterhin O05/O06/O11 und Review.

## Externer Relay (vorgeschlagen)

Separater Transportadapter /relay/v1 für Rendezvous und TURN-Credentials; noch kein Produkt-Wire-Vertrag. [Details](../server/README.md). Peer-Signaturen und Replay-Schutz weiterhin O05/O11. Lab-v1 bleibt unverändert.

## Lokales IPC-Laborprotokoll (implementiert, 03.12.2026)

Separat vom Netzwerk-Wire-Protokoll. Version 1, 4-Byte-Längenpräfix, maximal 64 KiB JSON, request_id streng monoton ab 1 je Socketverbindung; exchange (encoding_requested bool), status (vollständiger Medienzustand). Erste Anfrage immer false, 100-ms-Polling, 3-s-Steuerfreigabe, Status maximal 1 s alt, Reconnect mit OFF-Abgleich. Ausschließlich Laborkodierung mit sofortigem Verwerfen der H.264-Daten. Details und Schema siehe [CHILD_IPC.md](CHILD_IPC.md). Keine neue Wire-Entscheidung und kein Netzwerk-READY.

## Lokales IPC v2 (AV-Labor, 04.12.2026)

Nur explizit beidseitig --lab-av. Gleicher Transport/Framing und request_id wie v1, version=2, zusätzliche Statusfelder audio_initialized, sound_active, last_sound_at, audio_age, audio_blocks, audio_max_gap, audio_clipped. Beide Analysen müssen initialisiert und frisch sein, Audioalter inkl. Statusalter max. 1 s, ODER-Ereignis mit jüngstem Ereigniszeitpunkt. Kein Downgrade, v1-Kameramodus bleibt separat. Keine Änderung des Netzwerkprotokolls. Schema und Testablauf: [CHILD_AV.md](CHILD_AV.md).

## Fehlertolerantes lokales IPC v3 (lokale Laborimplementierung)

R20 erfordert separate Audio-/Videozustände, Fortschrittsalter, Fehlerursachen, Wiederanlaufgenerationen und unabhängige Freigaben. DEGRADED nicht als global ungesund oder READY interpretieren; gesunder Pfad darf mit aktueller Freigabe weiterlaufen, alter Status eines Pfads berechtigt diesen nicht zur Übertragung. Gemeinsame Lease/Authentifizierung bleiben unverändert fail-closed. Kein stiller Versionsrückfall. Netzwerkstatus und Empfangsfortschritt ebenfalls pfadweise, vollständiger Abgleich nach Reconnect; Produkt-Wire-Version und Schema offen. Siehe CHILD_MEDIA_RESILIENCE.md.

Lokaler Modus --lab-ipc-v3 auf beiden Prozessen implementiert. Exaktes Schema, individuelle Altersprüfung, 3-s-Lease, OFF-Quittierung je neuer Epoch und Testanleitung siehe [CHILD_IPC_V3.md](CHILD_IPC_V3.md). Generation fest 1 bis Recovery; kein Opus/Netz/READY. Hardwaretest offen.

## Lokales IPC v4 – Recovery-Labor

Expliziter neuer Modus --lab-recovery, v3 unverändert. Video-/Audiofreigabe jeweils mit beobachteter Mediengeneration; neue Generation erfordert neue Freigabe, Video-OFF-Abgleich bindet Epoch und Generation. Status um Recovery-Phase, Retry-Zähler, Restwartezeit und recovered_at ergänzt. Strenge Versionierung, kein Downgrade; Transport und Lease wie v3. Exaktes Schema [CHILD_RECOVERY.md](CHILD_RECOVERY.md). Kein Produkt-Wire-Vertrag.

## Mehr-Empfänger-Anforderungen R21 (07.12.2026; Entwurf, keine Wire-Änderung)

Je Elternclient unabhängige authentifizierte Sitzung mit eigener session_id, Heartbeat-/ACK-Sequenzen, Zeitüberwachung und Live-Lease. Ereignis-, Status- und Fehlermeldungen an beide berechtigte Sitzungen; Live-Anforderungen, Stop, Reconnect und Widerruf nur für die betreffende Sitzung auswerten. Gemeinsame Gerätekonfiguration und Konfliktregeln für parallele Befehle gesondert spezifizieren. Medienfreigabe aus gültigen Autorisierungen und Anforderungen ableiten; keine globale Freigabe durch einen unberechtigten Peer. Zwei Empfänger auch bei LAN, DIRECT und konfiguriertem Relay vorsehen. Keine neue verbindliche Wire-Spezifikation; bestehende Laborprotokolle/IPC unverändert.

## R22/R23 – Beschlossenes Konfigurationskonzept (07.12.2026)

get_config/set_config mit Rollenprüfung, erwarteter Konfigurationsrevision, request_id, validierter erlaubter Feldliste, Übernahmeergebnis und Änderungshinweis an autorisierte Peers. Netzwerkwechsel als gesonderte bestätigte Transaktion mit Status, Timeout und Rollback; WLAN-Zugangsdaten write-only. BLE-GATT als begrenzter Setup-Transport mit gemeinsamer Konfigurationssemantik und authentifizierter verschlüsselter Sitzung; Framing/MTU, Replay-Schutz und Bootstrap noch zu spezifizieren. WLAN-Scan, Profilanlage, Verbindungsstatus und Abschluss getrennt abbilden. Portal-Anmeldebefehle und spezifischer Portalstatus (R24) zurückgestellt. Keine neue verbindliche Wire-Spezifikation und keine Änderung bestehender Laborprotokolle. Siehe CONFIGURATION_PROVISIONING.md.


Klarstellung R01 (08.12.2026): Die Auflösung 1920×1080 im Statusbeispiel ist ein historisches Beispiel, keine feste Protokoll- oder Abnahmevorgabe. Tatsächliche Auflösung und Seitenverhältnis sind zu melden bzw. per SDP auszuhandeln; keine Remote-Konfigurationsoption für Auflösung/Bildausschnitt vorgesehen. Wire-Schema unverändert.


### D10c – Android-Runtime-Vergleich (15.12.2026)

Keine Änderung an IPC-v5-Wire-Schema oder D10c-Labor-ALPN babycam-real-media-lab/3. Bestehende offer/answer, ready15/ready60, alive/stop/done. Neue lokale Core-Option --lab-continuous, kein neuer Netzwerk-Grant durch IPC; Labor-Sitzungsbesitzer im Medienprozess nach mTLS und READY. Live-RTP an konkrete IPC-Generation gebunden, 5-s-Runtime-Lease durch Alive, kein DONE ohne bestätigten Peer/Core/Hardware/IPC-Cleanup. Nur kontinuierlicher Einmalvergleich; Status ohne RTP und produktiver Sitzungsvertrag folgen.

### I4.2 – Laborvariante für den realen Core

Nur explizit im Kinderclient-Modus. TLS 1.3 mit gegenseitiger Zertifikatsprüfung und SPKI-Freigabe, /lab/v1 und babycam.lab.v1 wie im [Android-Labor](ANDROID_NETWORK.md). In hello_response und status ist simulated zwingend false. Der Simulator verlangt weiter true. Status enthält zusätzlich supervision mit MONITORING, VERIFYING, MEDIA_UNHEALTHY, IPC_LOST oder CORE_UNAVAILABLE. Nur MONITORING darf gesunde Werte tragen. Die vier Health-Flags bestätigen den gemeinsamen Fortschritt, bei Ausfall sind alle unbestätigt und beide Alterswerte null. Keine individuelle Fehlerlokalisierung. Batterie unbekannt, ab I4.4 enthält event.motion die Bewegung und event.sound die VOX-Erkennung des laufenden Fensters einschließlich Nachlauf. Quellen bleiben bis zum Fensterende gesetzt. Nur bei MONITORING auswerten. Sonst sind beide false und die Erkennung unbestätigt. Änderungen werden beim nächsten Control-Abruf (500 ms) gemeldet. Keine Ereigniswarteschlange. Alte Server senden immer false, deshalb erst den Pi aktualisieren.

Frische Sitzungs-UUID je Verbindung, Boot-ID je Control-Prozess. Getrennte Heartbeats alle zwei Sekunden, Abbruch nach sechs Sekunden ohne Fortschritt bei Heartbeat oder Bestätigung. Status als Antwort auf get_status mit request_id und spontan mit null bei Wechsel oder alle zwei Sekunden. Keine Freigabe-, Medien- oder Administrationskommandos. [Test und Laufzeitgrenzen](I4.md).

### I4.5.1 – lokaler Sitzungsnachweis im Labor

Keine Änderung am Netzwerkformat. Bei MONITORING erzeugt Core je nichtleerer
Quellenkombination eine neue zufällige Kennung, sobald sich Zustand oder
Quellen ändern. Sie bleibt während HOLD erhalten. Control liest sie nur lokal.
Nach mTLS, Pinprüfung, Hello, beantwortetem get_status, eigenem bestätigtem
Heartbeat und empfangenem Peer-Heartbeat erneuert Control beim Statusabruf
(ca. 500 ms) einen Nachweis für Peer, Sitzung und Ereignis. Vor der ersten
Erneuerung steht der Versand des zugehörigen Status. Dies bestätigt keinen
Empfang durch Android. Die Datei /run/babycam-session/candidate.json
(0640, Verzeichnis 0750) wird atomar ersetzt. Control schreibt, Core liest
über babycam-status. Die Gegenrichtung bleibt /run/babycam-status.

Gültig bis zum frühesten von Ausgabe plus 1 s, letztem Heartbeat plus
4 s und letztem ACK plus 4 s, jeweils monotone Zeit. Sitzungsende löscht
die Datei. Schreibfehler oder Prozessstillstand können den letzten Nachweis
höchstens bis zum Ablauf bestehen lassen. Core akzeptiert nur die aktuelle
Ereigniskennung. Keine Steuerung von IPC-v5 oder RTP durch diese Datei.

### I4.5.2–6 – Ereignismedien im Labor

WSS und IPC v5 bleiben unverändert. Im integrierten Modus bleibt die lokale
Fensterkennung beim Hinzukommen einer zweiten Quelle bis IDLE oder Ausfall
erhalten. Zusätzliche Quellen werden weiter im Status gemeldet. Die
Sitzungsdatei wird ohne Übernahme in die Netzwerkdaten erneut geprüft.

Eigener TCP-Listener auf der WLAN-Adresse, Statusport plus eins, TLS 1.3
mit beidseitiger Identitätsprüfung und ALPN babycam-event-lab/1. Das
Telefon sendet nach erfolgreichem Handshake genau 36 ASCII-Bytes der
aktuellen Control-UUID in kanonischer Form, ohne Zeilenumbruch. Lesezeit
maximal 2 s. Die Kennung ist keine eigenständige Berechtigung. Media
bindet sie an den geprüften Peer und das aktuelle Ereignis. Anschließend
D10c offer/answer, direkte ICE-Paarprüfung, DTLS und ready60, alive und
stop/done. DONE bestätigt hier Transportbereinigung und Entzug der
Encoderanforderung, nicht das Ende der lokalen Analyse. Bei Entzug kann
die Verbindung ohne DONE enden. Neue Versuche authentifizieren sich erneut.
Der lokal geprüfte Nachweis wird für höchstens 350 ms zwischengespeichert,
nie über seine eigene Gültigkeit hinaus. Keine Produktfreigabe.

### I4.6.10 – Zeitdiagnose ohne Formatwechsel

Nach READY bleiben die 4 Byte Bestätigung und die 9 Byte Antwort unverändert.
Android sammelt Teilantworten innerhalb einer gemeinsamen Frist von 1000 ms
mit höchstens 200 ms je Leseversuch. Keine ACK-Wiederholung im selben
Austausch. Bei Fehler wird die Sitzung beendet, die nächste Verbindung
muss sämtliche Prüfungen erneut bestehen. Die lokale Nummer seq zählt je
Verbindung ab 1 und wird nicht auf der Leitung übertragen.

### I4.6.11 – Lokale Diagnose und Spurwiederanlauf

Unveränderte ALPN-, ACK- und Antwortformate. Geschlossene Spuren werden
aus der bisherigen Startmaske entfernt. Eine lokale Revision im Pi-Journal
ist kein Protokolltoken. Ein erneuter Start muss alle vorhandenen Prüfungen
bestehen. Android misst Fortschritt und Abdeckung getrennt. Ein Transport-EOF
allein belegt keinen absichtlichen Benutzerabbruch.

### I4.6.12 – Lokale Diagnose

ALPN, ACK, Fenster und Bitbelegung bleiben unverändert. Das Pfadbit setzt eine noch gültige native Eintragung voraus. Die drei zusätzlichen Felder am Ende von counters sind aktuelle Tiefe, Höchststand und asynchrone Fehler seit Erzeugung der Spur. Keine Änderung an IPC oder Netzwerkformat. Lokaler Nutzerstopp wird explizit protokolliert. Ein unerwartetes Transportende bleibt ein Verbindungsverlust, auch bei EOF.

### UPS-2 – bestehendes Laborfeld battery

Der Control-Dienst liest für Status-Push und get_status die letzte USV-Messung, unabhängig von der Medienfreigabe. Das bisherige Format bleibt erhalten. percent enthält eine ganze Schätzung von 0 bis 100 oder null. measurement_valid ist genau bei vorliegender Schätzung wahr. external_power und charging sind Schätzungen aus dem Akkustrom. Ab +50 mA false und false, bis −50 mA true und true, im Bereich ±20 mA true und false, sonst beide null. Bei ungültiger Messung beide null. Keine Rohspannung auf dem Draht. Bei fehlendem oder fehlerhaftem Datensatz, Zukunftszeit oder Alter ab 15 Sekunden ist die Messung ungültig. Der periodische Status läuft alle zwei Sekunden.

Android 0.2.9 zeigt im Kinderclientmodus ≈ an. Ohne ersten Messwert bleibt die Anzeige nicht gemessen. Nach einer gültigen Schätzung gelten die bestehenden Warnstufen bei höchstens 20 und 10 Prozent sowie unbekannt bei Ausfall. Ohne bestätigten Status seit sechs Sekunden verwirft Android die Schätzung. Simulierte Quellen behalten ihre Kennzeichnung.
