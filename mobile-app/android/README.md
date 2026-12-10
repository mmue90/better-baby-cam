# Android-App – Laborprototyp 0.1.0-alpha.1

**Nur Simulation, keine echten Kameras. Nicht zur Überwachung eines Kindes verwenden.** Dieser Stand prüft Zeitgeber, Hintergrunddienst und Alarmierung. Keine Netzwerkberechtigung, kein Pairing, kein WebRTC, keine Medien, keine Speicherung von Testprotokollen auf dem Gerät.

## Funktionen

- Zwei unabhängige simulierte Kinderclients, Heartbeat und ACK alle 2 s; Warnung bei 4 s, Alarm bei 6 s seit letzter gültiger Nachricht.
- Simulierter Link-/ACK-Verlust, Sensorfehler, Wiederverbindung, verzögerter Ausfall nach 15 s für Displaysperrtests.
- Foreground Service (specialUse für Offline-Laborsimulation), persistente Statusbenachrichtigung, lokale Alarmtöne und Vibration, Partial WakeLock nur während des Tests.
- Zeitmessung, festgehaltene Zeitgeberlücken und flüchtiges Ereignisprotokoll; Smartphone-Akku. Keine simulierten Kamera-Akkudaten als Messwerte.
- Stop mit Bestätigung; nach Prozesskill/Neustart keine automatische Wiederaufnahme und kein READY.

## Build und Test

Android Studio bzw. JDK 17, Android SDK 35, Gradle 8.9, AGP 8.7.3, Kotlin 2.1.21. Gradle ist fest im CI gewählt, Wrapper-Dateien sind noch nicht eingecheckt. Kotlin mit einfachen Android-Views für den isolierten Spike; Compose bleibt Ziel für die Produkt-App.

```bash
cd mobile-app/android
gradle --no-daemon :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

CI: Android prototype CI erzeugt eine Debug-APK als Actions-Artefakt und Testberichte. Debug hat eine eigene Application-ID mit .debug-Suffix; nicht für Updates der Release-App verwenden.

## Installation des GitHub-Prereleases

Geplant: signierte APK im [Releases-Bereich](https://github.com/mmue90/better-baby-cam/releases), zusätzlich SHA-256-Datei. Privates Repository: Anmeldung und Zugriff notwendig. APK auf Android öffnen, ggf. Installation aus dieser Quelle erlauben. Kein Google Play, kein automatisches Update. Signatur muss für Updates identisch bleiben, versionCode erhöhen. Details: [Release-Anleitung](../../docs/ANDROID_RELEASE.md).

## Laboranleitung

1. App öffnen, Benachrichtigungen erlauben, Alarm-Lautstärke und Audioausgabe prüfen.
2. Test starten, beide Kameras zeigen nach etwa 2 s simulierte Nachrichten. Testalarm hörbar/vibrierend prüfen.
3. Kamera 1 trennen, Warnung/Alarm relativ zum letzten HB/ACK prüfen; Kamera 2 muss unabhängig weiterlaufen.
4. Wiederverbinden; frischer HB und ACK erforderlich. ACK-Verlust und Sensorfehler einzeln testen.
5. Ausfall in 15 s planen, Display sperren. Alarmzeit messen; nach Entsperren Protokoll und größte Tick-Lücke prüfen.
6. Stop bestätigen. Keine weiteren Testtöne; Testbenachrichtigung verschwindet. Force-stop beendet auch die Alarmmöglichkeit.

Alle Geräte- und Integrationstests offen. Kein Anspruch auf Echtzeitgarantie; DND, Audio-Routing, Doze und OEM-Kills können Töne/Netz/Prozess verhindern. Die Simulation prüft keine reale WLAN-Verbindung oder Kinderclient-Funktion.

- [Architektur](../../docs/ANDROID_CLIENT.md)
- [Testplan](../../docs/ANDROID_TESTPLAN.md)
- [Protokoll](../../docs/PROTOCOL.md)
- [Sicherheit](../../docs/SECURITY.md)

## Alpha-2-Entwicklung – Abschnitt 1

Interne Simulation nutzt nun den Lab-v1-Codec und transportneutrale SessionSupervisor-Logik. Die Oberfläche bleibt Alpha 1; Status/Alarm sowie verzögerte Störung wie bisher prüfen. Noch kein INTERNET, mTLS oder echter Netzwerkmodus. Der spätere Adapter muss die Sendefristen und begrenzte Warteschlangen des Protokolls einhalten. Siehe [Netzwerkvertrag](../../docs/NETWORK_SECURITY_ALPHA2.md). Versionsnummer wird erst für den integrierten Alpha-2-Release erhöht.

## Alpha-2-Entwicklung – Abschnitt 2

Menü **Labor-Zertifikate verwalten** importiert und validiert die vom Simulator erzeugten client.p12, ca.pem und peers.json, speichert nach unabhängigem Fingerprint-Abgleich verschlüsselt oder löscht die lokale Identität. Keine Netzwerkberechtigung, noch kein echter WSS-Betrieb. Anleitung: [ANDROID_LAB_IDENTITY.md](../../docs/ANDROID_LAB_IDENTITY.md). JVM-Tests erzeugen temporäre Zertifikate mit JDK-keytool; AndroidKeyStore und tatsächlicher Import auf dem Smartphone sind separat zu prüfen.

## Alpha-2-Entwicklung – Abschnitt 3

**WSS-Labortest starten (manuelle IP)** verbindet bis zu vier provisionierte externe Testserver über mTLS/TLS 1.3 im ausgewählten eindeutigen WLAN. Import vorher über Labor-Zertifikate verwalten. Keine Discovery/IPv6/Medien; interne Simulation separat. [WSS-Anleitung und Tests](../../docs/ANDROID_NETWORK.md). CI-Debug-APK hat separate .debug-ID. Kein neuer Release.

Manuelle IP-Felder sind beim nächsten WSS-Test vorausgefüllt. Starten oder Speichern übernimmt die Auswahl, leere Felder löschen Einträge, Abbrechen lässt sie unverändert. Kein automatischer Start.

Bei fehlender Vibration: Alarmvibration in den Android-Systemeinstellungen prüfen, interne Simulation starten und Testalarm (3 s) auslösen. Die App zeigt getrennt, ob die Vibrationsanforderung ohne Ausnahme ausgeführt wurde oder ein Fehler vorliegt. Spürbarkeit bei gesperrtem Display und WSS-Ausfall separat testen. USAGE_ALARM ab API 29, VibratorManager ab API 31, VibrationAttributes ab API 33.

Ab Android 13 wird die Alarmvibration direkt über VibratorManager.vibrate mit CombinedVibration und USAGE_ALARM angefordert. Die neue Diagnose nennt ausdrücklich VibratorManager; bei fehlender spürbarer Ausgabe Systemdiagnose mit adb shell dumpsys vibrator_manager durchführen. Kein bestätigter Gerätefix.

WSS-Akkuanzeige und Warnungen: niedrig <=20 %, kritisch <=10 %, unbekannt bei fehlendem/ungültigem Status (Erststatus 6 s Frist). Laden und externe Stromversorgung getrennt. Akkuwarnung wiederholt alle 30 s, Link-/Sensoralarm alle 2 s vorrangig. Testserver-Befehle und Testanleitung siehe [ANDROID_NETWORK.md](../../docs/ANDROID_NETWORK.md). Vibration weiterhin ungeklärt; keine Gerätefreigabe.

Abschnitte 4/5: **WSS-Labortest / Geräte suchen** → 10-s-Suche, gefundene Adressen ausdrücklich übernehmen; manuelle Eingabe bleibt. **Alarmierung einstellen** (gestoppt): Benachrichtigung Standard, optional Alarm/Wecker. **Diagnoseprotokoll exportieren** vor Prozessende/neuem Test; Build-Revision anzeigen, bis zu 4096 flüchtige Einträge. Interne Ausfallverzögerung bis 8 h. [Geräteablauf und Messvorlage](../../docs/ANDROID_LAB_CHECKOUT.md). Kein Release/Produktfreigabe.

Alpha-2-Härtung: unvollständige Suche ohne Übernahme, Routenprüfung vor Übernahme, pro Kamera Versuchs-/Abbruchzähler und Fehlerkategorie. 0.1.0-alpha.2 / VersionCode 2 als Labor-Prerelease vorbereitet; [Obtainium und bestehender Release-Prozess](../../docs/ANDROID_RELEASE.md). Kein automatischer Update-/Überwachungsstart.

## UI und WebRTC-Empfängerbasis (Alpha-3-Entwicklung)

Überwachung (Liste/Raster), Ereignisse (Filter/Details), Einstellungen. Interne Fehlersteuerung in Kameradetails, Laborimport in Einstellungen, globale Alarmdetails im Statusbereich. Keine echten Medien/Produktkopplung/Fernkonfiguration. WSS-Ereignisse als Textbenachrichtigung; flüchtiges Journal, keine Bilder/Aufzeichnungen. Bei gestoppter Überwachung **Einstellungen → WebRTC-Empfängerprüfung (Labor)** starten: native H.264/Opus-recvonly-SDP-Prüfung, kein Netzwerk-/Decode-Test. Version 0.1.0-alpha.3 / Code 3 vorbereitet, bestehender manueller Release-Prozess unverändert. [Implementierung und Gerätetests](../../docs/ANDROID_WEBRTC_LAB.md).

## Lizenz

Eigener App-Code GPL-3.0-or-later ([Lizenz](../../LICENSE)). Direkte verfügbare Fremdlizenztexte und Projektlizenz in `app/src/main/assets/licenses/`; exakte AAR-/APK-Prüfung, vollständige Hinweise und sichtbare Lizenzseite noch offen. Korrespondierenden Quellcode zur Build-Revision für Empfänger bereitstellen. Siehe [Fremdlizenzinventar](../../THIRD_PARTY_NOTICES.md) und [Lizenzkonzept](../../docs/LICENSING.md).

Alpha 4 (A3b): **Einstellungen → Diagnose → A3b – synthetischer Medienempfang (15 s)**, bei gestopptem Test und isoliertem WLAN. Dedizierter mTLS-/ALPN-D10a-Sender auf Pi/Linux, kein gewöhnlicher WSS-Simulator. [Aufbau und Testbefehle](../../docs/ANDROID_A3B_MEDIA_LAB.md). Native Linux-Interop erfolgreich, Android-Gerätetest offen. Keine Medienanzeige/Produktfreigabe.
