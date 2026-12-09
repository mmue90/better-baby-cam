# Anforderungen

Version 0.1.0 -- verbindlich gemäß Projektanweisungen.

  ------------------------------------------------------------------------------------------------------
  ID                                  Anforderung
  ----------------------------------- ------------------------------------------------------------------
  R01                                 Möglichst großes unverzerrtes Kamerabildfeld; Auflösung und Seitenverhältnis nach Hardwarevalidierung

  R02                                 Bild und Ton über WLAN

  R03                                 Lokale direkte Kommunikation ohne externe Server bevorzugen

  R04                                 Externer Signaling-/TURN-Fallback bei Client Isolation

  R05                                 Direkt-WLAN ohne Router

  R06                                 Authentifizierte Ende-zu-Ende-Verschlüsselung

  R07                                 Sichere Gerätekopplung

  R08                                 Kontinuierliche Verbindungsüberwachung und Alarm am Elternclient

  R09                                 Lokale Bewegungs- und Geräuscherkennung

  R10                                 Ereignisgesteuerte Bild- und Tonübertragung

  R11                                 Automatische IR-Nachtsicht

  R12                                 Akkubetrieb beider Clients

  R13                                 USB-C-Laden bei gleichzeitigem Betrieb

  R14                                 Anzeige aller verbundenen Akkustände

  R15                                 Mehrere Kinderclients je Elternclient

  R16                                 Optionale Smartphone-App

  R17                                 Möglichst geringe Hardwarekosten bei Vorrang der Sicherheit

  R18                                 Keine standardmäßige Medienaufzeichnung

  R19                                 Elektrische, thermische und photobiologische Sicherheit
  ------------------------------------------------------------------------------------------------------

## Vorgeschlagene Zielwerte (nicht verbindlich bestätigt)

25 FPS als Ziel, H.264 2--4 Mbit/s, Opus mono 48 kHz/32 kbit/s; Nachtlaufzeit ≥8 h; Heartbeat 2 s, Warnung 4 s, Alarm 6 s; Ereignisnachlauf 30 s; Startlatenz \<1 s bei bestehender Sitzung. Siehe TESTPLAN.md.

## Ergänzung 04.12.2026 (durch Nutzer bestätigt)

**R20 – Fehlertolerante Medienüberwachung:** Bei einem isolierten Ausfall des Audio- oder Videopfads bleibt der jeweils funktionsfähige Medienpfad zur Überwachung verfügbar und wird bei autorisierter Verbindung weiter übertragen. Ein isolierter Medienfehler darf keine gemeinsame Abschaltung erzwingen. Eingeschränkte Überwachung muss eindeutig angezeigt und gemeldet werden; R06/R07/R08/R18/R19 gelten unverändert. Kontinuierliche Übertragung des verbliebenen Mediums als Rückfallstrategie zu R10 vorgeschlagen. Technische Umsetzung und Abnahme offen; siehe CHILD_MEDIA_RESILIENCE.md.

Ergänzung zu R09/R10 (Nutzerwunsch, 04.12.2026): Normales Atmen und leichtes Bettdeckenrascheln sollen keine akustische Ereignisauslösung verursachen. Relevante Geräusche sollen auch bei niedriger Lautstärke erkannt werden. Kalibrierung bei vorgesehenem Mikrofonabstand erforderlich; keine medizinische Atemüberwachung. Geräusch- und Bewegungserkennung bleiben getrennte Auslöser, Fehleralarme unverändert. Abnahme offen.

## Ergänzung 07.12.2026 (durch Nutzer bestätigt)

**R21 – Mehrere Elternclients je Kinderclient:** Ein Kinderclient muss wahlweise mit einem oder mit zwei unabhängig und sicher gekoppelten Elternclients gleichzeitig zur Überwachung betrieben werden können. Beide Elternclients müssen gleichzeitig Ereignisse, Bild und Ton gemäß R01/R02/R09/R10, Zustands- und Akkuinformationen sowie Verbindungs- und Medienfehler gemäß R08/R14/R20 empfangen können. Ein Verbindungsverlust, Abmelden oder Widerruf eines Elternclients darf die Überwachung durch den anderen autorisierten und weiterhin verbundenen Elternclient nicht unterbrechen. R03–R07, R15 und R18 bleiben unverändert. Zwei gleichzeitige Elternclients sind die verbindliche Mindestkapazität im Mehr-Empfänger-Betrieb; mehr als zwei sowie die Kombination mit Smartphone-Apps über diese Mindestkapazität hinaus sind noch nicht festgelegt. Implementierung und Abnahme offen.

## Ergänzung 07.12.2026 – Konfiguration und Netzwerkeinrichtung (Nutzeranforderungen)

**R22 – Fernkonfiguration:** Ein sicher gekoppelter, dazu berechtigter Elternclient muss die Benutzereinstellungen des Kinderclients lesen und ändern können. Änderungen sind zu validieren und ihr Ergebnis zu melden. R06/R07/R08/R19 bleiben unverändert.

**R23 – Bluetooth-Konfiguration:** Durch eine definierte physische Tastenbetätigung muss der Kinderclient einen zeitlich begrenzten, lokal nutzbaren Bluetooth-Konfigurationsmodus bereitstellen. Ein Elternclient oder die Android-App muss nach sicherer Authentifizierung Einstellungen vornehmen können, insbesondere WLAN-Profile einrichten bzw. ändern, auch ohne bestehende WLAN-Verbindung. Bluetooth ersetzt nicht die WLAN-Medienübertragung.

### Zurückgestellte Erweiterung (nicht im aktuellen Pflichtumfang)

**R24 – Captive Portal (zurückgestellt):** WLAN mit vorgeschalteter browserbasierter Anmeldeseite muss nutzbar sein. Ein Benutzer muss erforderliche Anmeldeschritte für den Kinderclient durchführen können; Portalstatus, fehlende Freigabe und erneute Anmeldepflicht müssen angezeigt werden. Keine Umgehung von Netzrichtlinien oder Zertifikatsprüfung. R03/R04/R05/R06/R08 bleiben unverändert. Unterstützte Portaltypen, technische Umsetzung und Abnahme offen; bei inkompatiblen Netzen klarer Fehler und alternative Verbindung.

R22 und R23 sind einschließlich des grundlegenden Umsetzungskonzepts durch den Nutzer beschlossen; Implementierung und Abnahme offen. R24 bleibt unter derselben ID als spätere Erweiterung erhalten, ist keine Abnahmebedingung der aktuellen Entwicklungsphase und wird erst nach gesonderter Freigabe wieder eingeplant. Siehe CONFIGURATION_PROVISIONING.md.

## Ergänzung 07.12.2026 – Android-UI

Die nutzerbestätigten Android-Anforderungen APP-R01–APP-R09 sind verbindlich in [APP_REQUIREMENTS.md](APP_REQUIREMENTS.md) dokumentiert. APP-R01–APP-R07 gelten für die erste App-Version, APP-R08 (Kameravorschau auf dem Sperrbildschirm) nach Plattformmachbarkeit; APP-R09 (ereignisbezogene Videoaufzeichnung mit derselben Aufbewahrungsdauer wie das Ereignisprotokoll) ist eine zukünftige Ausbaustufe, keine aktuelle Abnahmebedingung. R18 bleibt unverändert: keine standardmäßige Medienaufzeichnung. R21–R24 bleiben unverändert.

## Klarstellung 08.12.2026

Keine verbindliche 72-h-Dauerlaufvorgabe (T18 entfällt). R08, R12, R19 und übrige Anforderungen sowie bestehendes Nachtprofil bleiben unverändert. Der zweistündige D8e.6-Laborlauf ist eine Entwicklungsprüfung, keine neue Mindestbetriebsdauer.

R01 (Nutzerentscheidung 08.12.2026): Full-HD und 16:9 sind nicht mehr verbindlich; Bildausschnitt hat Vorrang. Feste Kameraauflösung nach D9a auswählen; keine zur Laufzeit konfigurierbaren Auflösungen/Bildausschnitte (D9b entfällt). Siehe CHILD_CAMERA_D9.md.

## Ergänzung 09.12.2026 – DEGRADED-Alarm (R08/R20, Nutzerentscheidung)

Bei einem bestehenden DEGRADED-Zustand löst der Elternclient den zugehörigen aktiven Medienfehleralarm erst aus, wenn der Zustand mindestens 1,000 s ununterbrochen anhält. Die Regel betrifft nur diesen Alarm, nicht die unmittelbare wahrheitsgemäße Statusanzeige, Diagnose, Ereignisbenachrichtigung, Medienfreigabe, Recovery oder andere Fehler-/Verbindungs-/Akku-Alarme. Keine Lockerung von Frische-, Lease- oder Authentifizierungsgrenzen.

Dedizierter Elternclient: verbindlich. Gleiche Regel als abgeleitete Vorgabe für Smartphone-App; Implementierung und Abnahme offen. Umsetzungsvorschlag: gleicher Alarmfilter für dedizierten Elternclient und Smartphone-App, getrennt je Kinderclient/Sitzung, monotone Zeit ab erstem gültigen DEGRADED-Status; Wiederholungsmeldungen starten den Timer nicht neu, bestätigte Erholung vor 1 s löscht ihn, getrennte Phasen nicht addieren, Sitzung/boot_id-Wechsel verwerfen alte Timer. Unbekannter/veralteter Status ist nicht gesund und folgt der eigenständigen Verbindungs-/Fehlerlogik. Statuswechsel zeitnah übertragen und an der Alarmgrenze hinreichend aktuelle gültige Zustandsinformation sicherstellen; reine Stille beweist kein fortbestehendes DEGRADED. Bei zu langsamer Statusübertragung muss die zuverlässige Unterdrückung kurzer Phasen geprüft werden. Keine Wire- oder Laufzeitänderung in diesem Schritt.
