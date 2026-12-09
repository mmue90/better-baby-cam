# Android-App – Anforderungen und UI-Grundaufbau

Version 0.2.0 | 07.12.2026 | Konzeptphase

Ergänzung zu [REQUIREMENTS.md](REQUIREMENTS.md) (insbesondere R06–R10, R14–R16, R18, R20–R23). Die folgenden Festlegungen stammen aus der Abstimmung zum UI. Keine Funktion ist aufgrund dieser Festlegungen als implementiert oder getestet bestätigt. Der aktuelle Laborprototyp ist davon getrennt.

## Beschlossene Anforderungen

| ID | Anforderung | Umfang |
|---|---|---|
| APP-R01 | Untere Hauptnavigation mit Überwachung, Ereignisse und Einstellungen; keine separate Geräteverwaltungsseite. | Erste Version |
| APP-R02 | Kinderclient-Übersicht ausschließlich als Listen- oder Rasteransicht; keine Fokusansicht. | Erste Version |
| APP-R03 | Kinderclient-Einstellungen über die Detailansicht des jeweiligen Kinderclients aufrufen. | Erste Version |
| APP-R04 | Kopplung neuer Kinderclients in den allgemeinen App-Einstellungen starten; Ersteinrichtung weiterhin per Assistent. | Erste Version |
| APP-R05 | Einheitliches Statusfarbschema gemäß Abschnitt unten; zusätzlich Text und Symbol. | Erste Version |
| APP-R06 | Ereignisseite mit Ereignisverlauf, Filtern und Ereignisdetails; zunächst ohne Medienaufzeichnung. | Erste Version |
| APP-R07 | Keine Einstelloberfläche für Bewegungserkennungsbereiche (ROI); zunächst gesamtes Bild auswerten. | Erste Version |
| APP-R08 | Bei Benachrichtigungen zu Bewegung oder Geräusch nach Möglichkeit aktuelles Kamerabild direkt auf dem Sperrbildschirm innerhalb der Benachrichtigung darstellen. | Erste Version, plattformabhängig; Machbarkeit testen |
| APP-R09 | Spätere Speicherung von ereignisbezogenen Videoaufnahmen mit derselben Aufbewahrungsdauer wie das Ereignisprotokoll; Wiedergabe über Ereignisdetails vorsehen. | Zukünftige Ausbaustufe |

## Statusfarben (beschlossen)

| Status | Farbe | Referenz-Hexwert |
|---|---|---|
| Überwachung aktiv | Grün | #22C55E |
| Liveübertragung | Blau | #3B82F6 |
| Bewegung/Geräusch erkannt | Gelb | #EAB308 |
| Warnung | Orange | #F97316 |
| Kritischer Fehler | Rot | #EF4444 |
| Inaktiv/unbekannt | Grau | #94A3B8 |

Kritische Fehler dürfen durch ein Medien- oder Ereignissymbol nicht verdeckt werden. Kontrastvarianten für helle und dunkle Oberflächen sind noch zu prüfen.

## Seitenhierarchie

- Überwachung → Listen-/Rasterübersicht → Kinderclient-Detailansicht → Vollbild bzw. Kinderclient-Einstellungen.
- Ereignisse → Ereignisverlauf, Filter, Ereignisdetails → später Video-Wiedergabe.
- Einstellungen → Kinderclient hinzufügen/koppeln, Darstellung und Bedienung, Audio und Alarmierung, Benachrichtigungen, Verbindung und Server, Hintergrundbetrieb und Energie, Datenschutz und Speicherung, Diagnose/App-Informationen.
- Alarmansicht global erreichbar; Einrichtung beim ersten Start.

R22/R23 bleiben verbindlich: autorisierte Fernkonfiguration mit bestätigter Übernahme und physisch aktivierbares BLE-Setup sind in den Kopplungs-/Einstellungsablauf einzubeziehen. R21 bleibt unverändert; die Auswahl einer Kamera in der UI begrenzt nicht die Zahl der gleichzeitig autorisierten Empfänger. R24 bleibt zurückgestellt.

## Umsetzungsvorschläge (noch nicht beschlossen)

### APP-R08: Sperrbildschirm

Android BigPictureStyle unterstützt Einzelbilder, keinen gewöhnlichen kontinuierlichen Videostream in einer Standardbenachrichtigung. Vorschlag: Ereignis sofort als Text melden, erstes frisches Bild aus authentifiziertem Videostream ergänzen, Aufnahmezeit anzeigen; optional sparsame Aktualisierungen derselben Benachrichtigung testen. Keine erneute akustische Meldung allein durch Bildaktualisierung. Bei Ereignisende oder Verbindungsverlust keine alte Aufnahme als live ausgeben. Antippen öffnet die betreffende Kamera nach ggf. notwendiger Entsperrung. Anzeige sensibler Bilder auf gesperrtem Gerät explizit freigeben lassen (standardmäßig aus); Android-/Herstellereinstellungen respektieren. Bei fehlendem Bild Textmeldung beibehalten. Keine appseitige dauerhafte Speicherung für Vorschauen; Systembenachrichtigungsverwaltung separat prüfen. Kritische Alarme bleiben unabhängig von der Bildverfügbarkeit.

Quellen: https://developer.android.com/develop/ui/compose/notifications/expanded ; https://developer.android.com/reference/kotlin/androidx/core/app/NotificationCompat.BigPictureStyle ; https://developer.android.com/reference/android/app/Notification

### APP-R09: Videoaufzeichnungen

R18 bleibt unverändert: keine standardmäßige Medienaufzeichnung. Vorschlag: später optionale, standardmäßig deaktivierte lokale Aufnahme auf dem Smartphone, verschlüsselt, ereignisbezogen und gemeinsam mit dem Ereigniseintrag automatisch löschen. Kein separater Aufbewahrungszeitraum; manuelles Löschen und verkürzte Fristen berücksichtigen. Keine Cloud-Pflicht. Tonaufzeichnung, Aufnahmeumfang, Speicherlimits, Verhalten bei fehlender Verbindung und Speicherort sind noch abzustimmen. Die erste App-Version speichert keine Videos. Sieben Tage Aufbewahrung des Ereignisprotokolls bleiben ein Vorschlag.

## Auswirkungen und offene Prüfungen

- APP-R07: ROI-Befehl set_motion_roi im bisherigen Protokoll kann für später reserviert bleiben; keine UI in erster Version. Keine Änderung des Wire-Vertrags.
- APP-R08: Test T14 um Sperrbildschirm, Benachrichtigungsberechtigungen, Bildverfügbarkeit, Datenschutz, Aktualisierungsfrequenz und Energieverbrauch erweitern. Ein echter Videostream in der Standardbenachrichtigung ist nicht zugesichert.
- APP-R09: Vor Implementierung Architektur, Sicherheitskonzept und Testplan um Aufnahme, Wiedergabe, Löschung und Speicherschutz ergänzen. Ereignis-ID und Medienzuordnung spezifizieren.
- Weitere Einstellungen und Designvorschläge aus UI-Entwurf 0.1.0 bleiben unbestätigt, soweit hier nicht ausdrücklich geändert.

## Versionshistorie

- 0.2.0 (07.12.2026): Hauptnavigation auf drei Punkte reduziert, Fokusansicht und ROI-UI gestrichen, Geräteverwaltung verlagert, Statusfarben und Ereignisseite bestätigt, Sperrbildschirmvorschau und spätere Videoaufzeichnung als Anforderungen ergänzt.

## Ergänzung 09.12.2026 – Alarmierung bei eingeschränkter Überwachung (R08/R20)

Abgeleitete Vorgabe für die App entsprechend dem beschlossenen Elternclient-Verhalten: Bei einem bestehenden DEGRADED-Zustand löst der Elternclient den zugehörigen aktiven Medienfehleralarm erst aus, wenn der Zustand mindestens 1,000 s ununterbrochen anhält. Die Regel betrifft nur diesen Alarm, nicht die unmittelbare wahrheitsgemäße Statusanzeige, Diagnose, Ereignisbenachrichtigung, Medienfreigabe, Recovery oder andere Fehler-/Verbindungs-/Akku-Alarme. Keine Lockerung von Frische-, Lease- oder Authentifizierungsgrenzen.

Umsetzungsvorschlag: gleicher Alarmfilter für dedizierten Elternclient und Smartphone-App, getrennt je Kinderclient/Sitzung, monotone Zeit ab erstem gültigen DEGRADED-Status; Wiederholungsmeldungen starten den Timer nicht neu, bestätigte Erholung vor 1 s löscht ihn, getrennte Phasen nicht addieren, Sitzung/boot_id-Wechsel verwerfen alte Timer. Unbekannter/veralteter Status ist nicht gesund und folgt der eigenständigen Verbindungs-/Fehlerlogik. Statuswechsel zeitnah übertragen und an der Alarmgrenze hinreichend aktuelle gültige Zustandsinformation sicherstellen; reine Stille beweist kein fortbestehendes DEGRADED. Bei zu langsamer Statusübertragung muss die zuverlässige Unterdrückung kurzer Phasen geprüft werden. Keine Wire- oder Laufzeitänderung in diesem Schritt.

Implementierung und Abnahme offen. Keine Änderung der APP-R01–09, keine zusätzliche Verzögerung der bestehenden Link-/kritischen Alarmierung.

## Implementierungsstand 09.12.2026 – UI-Labor und WebRTC-Basis

| Anforderung | Stand |
|---|---|
| APP-R01 | Drei Navigationsbereiche implementiert, globale Alarmdetails; keine Geräteverwaltungsseite |
| APP-R02 | Liste/Raster umschaltbar und gespeichert, Detailansicht; kein Medienbild/Fokusansicht |
| APP-R03 | Kinderclient-Einstellungen in Detailansicht erreichbar, R22-Backend offen |
| APP-R04 | Laborimport/Kopplungseinstieg in Einstellungen, erster Einrichtungsdialog; Produkt-Pairing/BLE (R23) offen |
| APP-R05 | Beschlossene Statusfarben/Symbole/Text, Fehlerpriorität, Live-Blau erst bei Medienfortschritt; Kontrast/Gerätetest offen |
| APP-R06 | Flüchtiges gefiltertes Laborjournal mit Details, max. 512 Einträge; persistenter Produktverlauf offen |
| APP-R07 | Keine ROI-UI |
| APP-R08 | Separater Text-Ereigniskanal, Sperrbildschirm-Bilder noch nicht implementiert |
| APP-R09 | Zukunft, keine Aufzeichnung |

Native Views für diesen Schritt; Compose und vollständige Produktfunktionen bleiben offen. Native WebRTC-Empfängerprüfung ohne ICE/Medien als A3a implementiert. Die DEGRADED-1-s-Regel benötigt einen frischen produktspezifischen Medienstatus; bestehende Alpha-2-Alarme unverändert. [Details und Testplan](ANDROID_WEBRTC_LAB.md). Keine Abnahme.

## Ergänzung 09.12.2026 – reine Vibrationsalarmierung

Nutzeranforderung: Überwachung in allen App-Betriebsarten auch bei Lautstärke 0 der gewählten Android-Ausgabekategorie ermöglichen, sofern Vibration als Alarmweg verfügbar ist. Kein automatischer Wechsel der Ausgabekategorie, keine Lautstärkeerhöhung, kein Umgehen von Lautlos-/Nicht-stören- oder Vibrationssystemeinstellungen. Gemeinsame Vorprüfung für Simulation und WSS sowie zukünftige Überwachungsmodi: Benachrichtigungen/Status- und Alarmkanal erforderlich; mindestens Ton oder prinzipiell verfügbarer Vibrator mit Berechtigung. Vollständig lautloser Benachrichtigungsmodus ohne Vibration blockiert nur, wenn kein Tonweg verfügbar ist. Absichtlich stummer Ton ist kein Ausgabefehler; während des Betriebs aktuelle Ausgabeeinstellungen berücksichtigen, ohne die Überwachung zu stoppen. Vibration muss auf dem realen Gerät geprüft werden; Hardware/Berechtigung bzw. eine angenommene Anforderung beweisen keine physische Ausgabe. WebRTC-Empfangsprobe ohne Überwachungs-/Alarmfunktion bleibt unabhängig. Keine Änderung der Alarmfristen oder Netz-/Medienlogik.
