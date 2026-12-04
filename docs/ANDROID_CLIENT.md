# Android-Client – Architektur und Funktionskonzept

Stand 30.11.2026, Konzept 0.2.1-dev. D13–D15, D17/D18 vorgeschlagen; Teilimplementierung und Tests siehe Implementierungsstand. Anforderungen R01–R19 bleiben unverändert.

## Ziel und Abgrenzung
Native Empfänger-App als Alternative zum dedizierten Elternclient. Kein Cloud-Konto, keine Aufzeichnung, keine lokale Bewegungserkennung, kein Gegensprechen im MVP. Mindestens zwei Kameras unabhängig überwachen; eine aktive Zuschauer-Sitzung je Kamera gemäß D08, kein stilles Verdrängen eines anderen Elternclients. Smartphone-Akku und alle ausgewählten Kinderclients anzeigen. R12/R13 beim Smartphone geräteabhängig prüfen.

## Technologie
Kotlin, Android Studio, Gradle Kotlin DSL, Compose/Material 3, ViewModel, Coroutines/StateFlow, DataStore für nicht geheime Einstellungen, OkHttp für HTTPS/WSS, NsdManager, ConnectivityManager, native libwebrtc mit MediaCodec-Hardwaredecoder bevorzugt, ZXing offline für QR. minSdk 29 als Kandidat, compile/target SDK und reproduzierbar gepinnte Bibliotheken nach Kompatibilitäts- und Lizenzprüfung. WebRTC-AAR Herkunft, ABI arm64-v8a (weitere nach Bedarf), Sicherheitsupdates, H.264-Profil und GStreamer-Interop vor Festlegung prüfen. Keine proprietäre Cloud-Abhängigkeit.

## Module und Besitz
```text
mobile-app/android/
  app/                 # Activity, Navigation, Compose, ViewModels
  core/model/          # DeviceId, CameraState, AlarmState
  core/protocol/       # versionierte Wire-Modelle, Schema-Prüfung
  core/security/       # IdentityStore, PairingManager, PeerAuthenticator
  core/network/        # Discovery, NetworkSelector, Signaling, Relay
  core/media/          # WebRtcEngine, CameraSession, AudioRouter
  core/monitoring/     # MonitoringService, SessionSupervisor, AlarmManager
  core/storage/        # PeerStore, Preferences
  core/testing/        # FakeClock, FakeTransport, Simulatoradapter
```
Logische Module, zunächst bei Bedarf Packages statt vieler Gradle-Module. MonitoringService besitzt Sitzungen und Audio, unabhängig von Activity/Rotation. Pro Kamera serialisierte Zustandsmaschine, SupervisorJob isoliert Fehler; gemeinsame PeerConnectionFactory, getrennte PeerConnections. Native Callbacks auf kontrollierten Dispatcher, keine blockierenden UI-Aufrufe. StateFlow immutable Snapshots an UI, Binder ohne Export; UI-Aktionen an Service. Keine Medien in Datenbank. Ressourcen beim Stop/Disconnect deterministisch freigeben, verspätete Callbacks anhand session generation verwerfen.

## Netz und Kopplung
LOCAL_ONLY: auf WLAN _babycam._tcp.local. via NSD suchen, auf TCP 8443 authentifiziertes TLS-Signaling; bekannte zuletzt gültige Adresse oder manuelle IP als Discovery-Fallback, niemals Identität aus IP/TXT ableiten. Kein externer DNS/STUN/TURN/FCM/Telemetry. AUTO: 5 s lokaler Versuch, dann nur nach eingerichteter und explizit erlaubter Relay-Konfiguration WSS 443 und ICE/TURN; lokaler Pfad bevorzugt. Relay-Rendezvous ohne mDNS ist O06. Retry 1–15 s mit Jitter je Kamera, Netzwechsel triggert Neuaufbau/ICE-Restart; alte Sitzung nicht als gesund übernehmen. Netzwerkmodus und Medienroute getrennt, Mobilfunk-Fallback standardmäßig aus, explizite Freigabe erforderlich. Sockets/DNS und native ICE-Kandidaten auf zulässige Netzwerke beschränken, insbesondere bei WLAN ohne Internet und parallelem Mobilfunk; tatsächliche Route per ICE stats prüfen, Paketmitschnitt als Gate.
DIRECT: bevorzugt Smartphone als Station an gesichertem AP eines Kinderclients (neue Variante zu D07), WifiNetworkSpecifier ab API 29 oder manuelle Systemeinstellung; Nutzerzustimmung, Network-Callback halten; mehrere Kinderclients müssen demselben AP beitreten können, kein gleichzeitiges Verbinden mit mehreren unabhängigen APs voraussetzen. Alternative Android LocalOnlyHotspot mit vom System gelieferten Zugangsdaten und Provisionierung; AP-Lebensdauer, Client-Kommunikation und OEM-Limits testen. AP-Rolle/Provisionierung im Kinderclient erweitern, kein nahtloser Wechsel garantiert. Keine WLAN-Passwörter in Logs. Bei Wechsel Alarm aktiv lassen.
Pairing: QR lokal scannen (ID, Ed25519-Public-Key, 128-Bit-Geheimnis), physisches 120-s-Fenster, authentifiziertes TLS mit Schlüsselbindung, explizite Bestätigung beider Rollen, kein Trust-all. QR-Lebenszyklus, TLS-Zertifikatsbindung, Nonces und kanonische Signaturen gemäß SECURITY vor Implementierung spezifizieren. WLAN-Daten nur nach Authentifizierung übermitteln. Peer-ID und Public-Key lokal speichern; keine automatische Vertrauensübernahme aus mDNS. Widerruf auf Kamera bestätigen; offline Widerruf als ausstehend anzeigen.

## Medien und Ereignisse
H.264 1080p25 Ziel, Baseline/packetization-mode 1, SPS/PPS und frische IDR, Opus mono 48 kHz; recvonly, keine Kamera-/Mikrofonaufnahme am Smartphone außer QR-Kamera im sichtbaren Pairing. DTLS-SRTP und SCTP/DTLS, signiertes SDP samt Fingerprint vor Medienannahme; ICE-Kandidaten authentifiziert binden. TURN entschlüsselt keine Medien. Im Leerlauf keine Medien-RTP-Nutzdaten, DataChannels bleiben aktiv. Event startet beide Medien automatisch, 30 s Nachlauf am Sender. Manuell start_live mit 120-s-Lease, stop_live bei Verlassen/Stop, bei fortgesetztem explizitem Abruf rechtzeitig erneuern (Semantik O11). Kein Prebuffer, keine Speicherung, kein eingefrorenes Livebild. Hintergrund: Video-Sink abkoppeln, Decoder-/Netzlast messen; keine Änderung des Sendervertrags ohne Protokollentscheidung. Audio auch bei ausgeschaltetem Display. Mehrkamera: alle Heartbeats und Events, zunächst eine ausgewählte Videoansicht und eine hörbare Audioquelle; aktive Ereignisse sichtbar und akustisch signalisieren, andere Streams ggf. empfangen/verwerfen, keine Ereignisse still unterdrücken. Priorität Verbindungs-/Sensorfehler > Ereignis > Akkuhinweis; keine automatische dauerhafte Umschaltung bei manuellem Fokus. Zwei gleichzeitige Full-HD-Sender testen; Überlast sichtbar, nie als gesund verschleiern.

## Zustände und Überwachung
Je Kamera DISCONNECTED, DISCOVERING, AUTHENTICATING, CONNECTING, SYNCING, MONITORING, STREAMING, DEGRADED, RECONNECTING, STOPPED; getrennt Link, Sensor-Gesundheit, Medien, Batterie und Alarm. Erst nach Authentifizierung, aktuellem Status und gültigen Heartbeats/ACKs gesund. Heartbeat beidseitig 2 s, Warnung 4 s, Alarm 6 s seit letzter gültiger Nachricht (ACK-Fortschritt separat überwachen); SystemClock.elapsedRealtime, Sitzung/boot_id/Sequenz prüfen, Duplikate und alte ACKs verwerfen. Einseitigen Ausfall erkennen. Kamera-/Audioalter laut Architektur prüfen, Sensorfehler auch bei intakter Verbindung alarmieren; fehlende erwartete Frames/Audio bei STREAMING melden, nicht im MONITORING. Status alle 10 s; nach 30 s Akku unbekannt, nie 0 als Ersatz. Alarm bei Wiederverbindung erst nach frischem vollständigem Zustandsabgleich und gültigem Heartbeat/ACK auflösen; manueller Quittierknopf stoppt nur Ton zeitlich begrenzt, Fehler bleibt sichtbar und erneute Eskalation; neue Kameraalarme unabhängig. Nutzer-Stop deutlich als nicht überwacht, kein automatisches READY. Startversuche ohne Kontakt ebenfalls alarmieren (Zeitbudget ab Überwachungsstart). Smartphone-Akku BatteryManager/ACTION_BATTERY_CHANGED, Ladezustand separat, niedriger Akkustand warnen; Schwellen 20/10 % Kandidaten.

## Android-Hintergrundbetrieb
Nutzer startet Überwachung sichtbar; laufender Foreground Service mit persistenter Notification, Status pro Kamera, Stop-Aktion mit Bestätigung. connectedDevice als Kandidat mit passenden Manifest-Berechtigungen/Voraussetzungen, mediaPlayback für tatsächliche Audioausgabe falls nötig; Typen und Store-Regeln prüfen. Kein WorkManager/AlarmManager als 2-s-Taktgeber, kein Push-Zwang. Partial WakeLock nur während aktiver Überwachung mit kontrollierter Freigabe; WLAN-Locks nur nach Messung, keine Annahme dass Locks Doze-Netzsperren aufheben. Doze, App Standby, OEM-Kills, Energiesparmodus, Task-Manager-Stop und Force-stop können Überwachung beenden; FGS ist keine Garantie. Nach Prozessneustart immer ungesund bis Neuverbindung; kein stiller Boot-Autostart, keine Umgehung von OS-Restriktionen. Bei fehlender Alarmfähigkeit keine Freigabe der Überwachung; vor Start Berechtigungen, Notification-Kanäle, Lautstärke, Ausgabeweg, DND und Energiestatus prüfen, Testalarm anbieten. DND/Headset/Telefonat können Ton verhindern; keine erzwungene Umgehung, sichtbarer Warnhinweis, Vibration/Notification soweit erlaubt. Alarmton lokal ohne Internet, separate Kanäle für laufenden Dienst, Fehler und Ereignisse, AudioFocus/AudioAttributes testen. Keine Garantie bei Prozessbeendigung, leerem Akku oder stummgeschaltetem Gerät; dedizierten Elternclient als Alternative empfehlen. Kinderclient erkennt fehlende ACKs und zeigt lokalen Fehler; kein Versprechen eines Smartphone-Alarms bei getötetem Prozess.
Berechtigungen: INTERNET, ACCESS_NETWORK_STATE, ACCESS_WIFI_STATE, ggf. CHANGE_WIFI_STATE/CHANGE_WIFI_MULTICAST_STATE, WAKE_LOCK, VIBRATE, FOREGROUND_SERVICE und typbezogene Rechte ab API 34; POST_NOTIFICATIONS ab 33; CAMERA nur QR, kein RECORD_AUDIO; NEARBY_WIFI_DEVICES ab 33 für betreffende WLAN-APIs, ältere Versionen ggf. Standortrecht/aktivierte Standortdienste, ACCESS_LOCAL_NETWORK bei relevanter neuer SDK-Version (Android 17/API 37 laut Dokumentation); minimal und kontextbezogen, Ablehnung sichtbar. Kein pauschales Standorttracking. Berechtigungen und Hintergrundrestriktionen je Ziel-SDK prüfen.

## Sicherheit und Speicherung
Ed25519 beibehalten; Android Keystore-Unterstützung nicht über alle Geräte voraussetzen. Kandidat: native Keystore-Ed25519 wenn verfügbar, sonst etablierte Ed25519-Bibliothek und privater Schlüssel verschlüsselt mit nicht exportierbarem AES-GCM-Keystore-Schlüssel (zufällige Nonce je Verschlüsselung); schwächerer Schutz im Prozess dokumentieren, keine stillen Downgrades, Review O05. Kein eigener Kryptocode. PeerStore app-private, sensible Daten verschlüsselt, Backup/Transferregeln schließen Identität, Pairing, WLAN und Peer-Geheimnisse aus; Neuinstallation erfordert erneute Kopplung. Keine Schlüssel/SDP/Frames in Logs, keine Analytics; FLAG_SECURE für Medienansicht prüfen. Rollen Viewer/Admin nach gemeinsamem Schema, Fernkonfiguration nur autorisiert. Release-Signatur, Abhängigkeitsscans und sichere Updates vor Freigabe.

## UI
Startseite mit Kamera-Karten (Name, Verbindung, Route, Akku, Nachtstatus, Ereignis, Sensorfehler); globaler Überwachungsstatus und Telefonakku. Detailseite mit Livebild proportional, Ereignis/Live/Standby klar getrennt, Audioauswahl, Konfiguration mit bestätigter Antwort. Pairing-Assistent QR, Taster, Netzmodus, Testalarm; Einstellungen für Relay, Alarm, Kamera-Namen und Diagnose ohne Geheimnisse. Dunkles Nachtdesign, große Touchflächen, TalkBack, Fehler nicht nur farblich. Kein automatisches Einschalten des Displays als Voraussetzung für Alarm.

## Freigabe
Siehe ANDROID_TESTPLAN.md. Erst Simulator/Unit-Tests, dann Android-Interop mit Kinderclient, danach echte Geräte und 72-h-Test. Kein produktiver Einsatz vor dokumentierter Validierung. Abhängigkeiten: O05/O06/O07/O11, Kinderclient-AP, WebRTC-Interop, Audio-/OEM-Verhalten. Keine Hardwareänderung am Kinderclient beschlossen; Softwareänderungen sind Vorschläge.

## Technische Referenzen (abgerufen 30.11.2026)
- https://developer.android.com/develop/background-work/services/fgs/service-types
- https://developer.android.com/training/monitoring-device-state/doze-standby
- https://developer.android.com/reference/kotlin/android/net/wifi/WifiNetworkSpecifier
- https://developer.android.com/develop/connectivity/wifi/localonlyhotspot
- https://developer.android.com/reference/android/net/nsd/NsdManager
- https://developer.android.com/privacy-and-security/local-network-permission
- https://developer.android.com/privacy-and-security/keystore

## Implementierungsstand 01.12.2026

Laborprototyp 0.1.0-alpha.1 im Aufgabenbranch: Kotlin, API 29–35 (target 35), lokale Simulation, 2-s-Takt/4-s-Warnung/6-s-Alarm, unabhängige Kameras, specialUse-FGS mit WakeLock, Alarmton/Vibration und verzögerter Ausfall. Android-Views statt Compose und flüchtige Snapshots statt vollständiger MVVM-Module für diesen Spike. Kein echter Netzwerk-/Medienpfad, kein sicherheitskritischer Wire-Ersatz. Produktarchitektur bleibt vorgeschlagen. Zeitgeberlücken werden im Testlauf festgehalten; Prozesskill kann Alarm verhindern. Siehe [Labor-App](../mobile-app/android/README.md) und [GitHub-Verteilung](ANDROID_RELEASE.md). CI und erster manueller Laborlauf erfolgreich (siehe [Testergebnisse](ANDROID_TESTRESULTS.md)); keine vollständige Abnahme.

## Alpha-2-Schnittstellenentwurf (D19)

Siehe [sichere Netzwerkkommunikation](NETWORK_SECURITY_ALPHA2.md). Labormodus erhält manuell provisionierte mTLS-Identitäten, WSS, getrenntes DNS-SD und WLAN-gebundene Sockets, unabhängige HB/ACK-Sitzungen, Statusabgleich und Alarm bei realem Netzverlust. GrapheneOS-Netzberechtigung und FGS-Typ connectedDevice für Netzbetrieb prüfen. Interne Simulation bleibt erhalten. Keine echte Medienübertragung und kein Produkt-QR-Pairing in Alpha 2; keine Implementierung in diesem Schritt.

## Alpha 2 – Abschnitt 1 (Implementierung im Aufgabenbranch)

CameraTransport, MessageCodec, LabMessage, SessionSupervisor und SimulationTransport implementiert. Die interne Simulation nutzt validierte Lab-v1-JSON-Nachrichten einschließlich Hello, Statusabgleich, unabhängigen HB/ACK-Zeitgebern und Reconnect mit Generationen. Der Foreground Service/Alarmweg bleibt unverändert. Kein reales Netzwerk, kein TLS-Nachweis, keine Zertifikatsablage. Gson 2.13.2 als strikter Streaming-Tokenizer, zusätzliche Feld-/Duplikat-/Größenprüfung. Vor WSS-Anbindung Sendefortschritt, Queue-Limits und Threading des Adapters prüfen; send() im aktuellen In-Process-Transport ist synchron und blockiert nicht. Abschnitt 2: Zertifikate und TLS. App-Version bleibt alpha.1 bis integrierter Alpha-2-Release; kein Release in diesem Branch.

## Alpha 2 – Abschnitt 2 (Implementierung im Aufgabenbranch)

[Laboridentität und TLS](ANDROID_LAB_IDENTITY.md): Import der vorhandenen Simulator-Dateien client.p12, ca.pem, peers.json; expliziter Fingerprint-Abgleich, app-private AES-GCM-Ablage mit AndroidKeyStore, individuelle TLS-1.3-Clientidentität und gepinnte Serverprüfung. Lokale Verwaltungsoberfläche; kein WSS-Adapter/INTERNET, keine Änderung der internen Simulation. JVM-Tests und Gerätematrix getrennt; reale Android-Provider-/PKI-Interop noch offen. Abschnitt 3 bindet die authentifizierte Verbindung an WSS und WLAN.

## Alpha 2 – Abschnitt 3 (Implementierung im Aufgabenbranch)

[WSS-Netzwerkbetrieb](ANDROID_NETWORK.md): WebSocketTransport mit vorab authentifiziertem TLS-Socket, Java-WebSocket 1.6.0, WLAN-Bindung und manueller numerischer IPv4, unabhängige RemoteCamera-Sitzungen, bestätigter Sendefortschritt, Statusanzeige und connectedDevice-FGS. Interne Simulation separat. Discovery/komfortable Geräteverwaltung und Diagnoseexport folgen Abschnitt 4. Keine Medien, kein Release; JVM-/Android-Gerätetests getrennt.

Manuelle Serveradressen bleiben lokal gespeichert (ServerAddressStore), werden an den aktuellen Vertrauenskontext gebunden und vor dem WSS-Test vorausgefüllt. Keine automatische Verbindung oder neue Zulassung aus Adressdaten. Siehe [ANDROID_NETWORK.md](ANDROID_NETWORK.md).

Alpha-2-Labor: BatteryMonitor je externer WSS-Kamera, Akkuwarnung <=20 % (kritisch <=10 %) oder unbekannt, 6 s Startfrist bei fehlendem Erststatus; Lade- und externe Versorgung unabhängig angezeigt. Warnanforderung alle 30 s bzw. bei Warnstufenwechsel, Verbindungs-/Sensoralarm hat Vorrang. Schwellen Labor-Entwurf; T12/T44/T30/T43 Geräteprüfung offen. Keine Wire-Änderung.

Abschnitt 4/5: explizite WLAN-gebundene DNS-SD-Suche ab API 33 mit Adresshinweisen nur für provisionierte Identitäten; manuelle Eingabe bleibt. Lokale Alarmkategorie NOTIFICATION standardmäßig, ALARM optional; Änderung nur gestoppt. Langzeitdiagnose flüchtig, expliziter Text-Export, keine Geheimnisse. Native Views bleiben; produktive Gerätekopplung/Compose und automatische Re-Discovery später. [Gerätetestablauf](ANDROID_LAB_CHECKOUT.md).

R20 (04.12.2026): Normaler Ereignisbetrieb bleibt bestehen. Bei isoliertem Audio-/Videoausfall gesunden empfangenen Track weiter abspielen und Teilausfall klar anzeigen/akustisch melden, auch bei gesundem Heartbeat. Kontinuierlicher Rückfallstream vom Sender vorgeschlagen. Empfangsfehler getrennt prüfen; keine Stille oder eingefrorenes Bild als funktionierendes Medium ausgeben. Quittierung beeinflusst nicht den gesunden Track; Recovery erst nach validierter Wiederherstellung. Zielarchitektur, noch keine App-Implementierung oder Interop-Validierung. Siehe CHILD_MEDIA_RESILIENCE.md.
