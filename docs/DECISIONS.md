# Entscheidungsregister

D02, D11, D12, D16 und die Betriebsart für I4.6 sind beschlossen; übrige Entscheidungen sind vorgeschlagen. Implementierung und Tests werden getrennt erfasst. Anforderungen stehen in REQUIREMENTS.md.

## I4.6 – Betriebsart beschlossen am 21.12.2026

Während aktiver Überwachung gilt „ICE/DTLS verbunden, Medien gesperrt“. Der vorbereitete Transport gewährt keine Medienberechtigung. Ziel ist ein schneller Ereignisstart im laufenden Betrieb. Die bisherige Zurückstellung der Geräteboot-Optimierung bleibt bestehen. [Arbeitspakete und vorgeschlagene Zeiten](I4.md#i46--webrtc-bereitschaft-und-schneller-ereignisstart) sind offen.

  ---------------------------------------------------------------------------------------------------------------------------------
  ID                      Vorschlag                                      Begründung / Risiko
  ----------------------- ---------------------------------------------- ----------------------------------------------------------
  D01                     Pi Zero 2 W + IMX219 NoIR                      Hardwareencoder, geringe Kosten; RAM/Last testen

  D02                     UPS HAT (D), 2 × 21700, Direktmontage          Beschlossen; mechanischer Test T20 sowie Revision und Schutz offen

  D03                     INMP441 + VEML7700                             Digitale Sensorik; ALSA/I²C prüfen

  D04                     940-nm-IR, MOSFET                              Unauffällige Nachtsicht; optische Sicherheit offen

  D05                     Zwei Python-Prozesse                           Fehlerisolation; IPC und Ressourcen messen

  D06                     WebRTC H.264/Opus                              Standardprotokoll; Pipeline und Authentifizierung prüfen

  D07                     LAN vor TURN, optional Direkt-AP               Offline-Fähigkeit; Isolation und Discovery testen

  D08                     Ein Zuschauer je Kamera (historisch)           Durch R21 überholt; siehe Ergänzung 07.12.2026

  D09                     Ereignisgesteuertes Encoding, kein Prebuffer   Datenschutz und Energie; Startlatenz prüfen

  D10                     Elternclient Pi-Kandidat, Android zuerst       Noch keine Hardwareentscheidung
  ---------------------------------------------------------------------------------------------------------------------------------

## D02 – 25.11.2026

Status: beschlossen durch Nutzer; nicht implementiert oder getestet. Direktmontage am Pi Zero 2 W über Pogo-Pins 2/9 (5 V/GND), 3/5 (I²C) und zwei GPIO-nahe Befestigungslöcher (58 mm). Begründung: weniger Verdrahtung, passende nominelle Geometrie. Keine bestätigte Herstellerfreigabe für diese Kombination. Separate Montage als Rückfalloption. O01/O15 und T11/T16/T20 bleiben offen; Zelltyp nicht freigegeben.

Änderungen mit Datum, Status, Alternativen, Begründung, Auswirkungen und zugehörigen Tests dokumentieren. Status: vorgeschlagen / beschlossen / implementiert / getestet / verworfen.

## D11 – 01.12.2026

Beschlossen durch Nutzer: Raspberry Pi OS Lite (64 Bit, arm64) für den Kinderclient; Trixie als aktuelle Entwicklungsbasis. Gründe: Paketverfügbarkeit, Wartbarkeit und potenzielle CPU-Vorteile. 32 Bit bleibt nur Rückfalloption nach Ressourcenmessung. Hardwareencoder, I²S, RAM und Energieverbrauch sind nicht validiert (O03, T21, T22).

## D12 – 01.12.2026

Beschlossen durch Nutzer: SD-Karte mit Raspberry Pi Imager vorbereiten, danach reproduzierbare Grundinstallation über ein Bash-Skript per SSH. Kein eigenes OS-Image und kein cloud-init-Projekt nötig. Installationsskript im Repository; keine WLAN-Zugangsdaten oder Schlüssel im Git. O13 teilweise implementiert, Zielhardwaretest offen (T21).
## Android – 30.11.2026 (alle vorgeschlagen)

| ID | Vorschlag | Alternative / Risiko / Tests |
|---|---|---|
| D17 | Kotlin/Compose, API 29, native WebRTC | Flutter/Web-App; mehr Kontrolle über OS, AAR/Interop prüfen (T27/T35) |
| D18 | Nutzerinitiierter Foreground Service | Push/WorkManager ungeeignet für lokalen 2-s-Takt; OS-Grenzen (T37/T38/T23/T30) |
| D13 | Smartphone Station am Kinderclient-AP, optional LocalOnlyHotspot | Elternclient-AP bleibt möglich; neue Provisionierung, OEM-Risiko (T25) |
| D14 | Ed25519 mit Keystore bzw. verschlüsselter Bibliotheksidentität | Hardwareunterstützung nicht garantiert, Sicherheitsreview (T26) |
| D15 | Mehrkameraüberwachung, ausgewählte Audio-/Videoquelle | Mehrfachwiedergabe später; keine unterdrückten Alarme, Last prüfen (T28) |

## D16 – 01.12.2026

Beschlossen durch Nutzer: Android-App als APK direkt über GitHub Releases verteilen, ohne Google Play. Umsetzungsvorschlag: getrennte Labor-App-ID, manuelles Prerelease auf main, persistenter privater Signierschlüssel in Actions-Secrets, APK-Signaturprüfung und SHA-256. Workflow umgesetzt; erster Labor-Prerelease veröffentlicht. Keine Produktfreigabe. Siehe [ANDROID_RELEASE.md](ANDROID_RELEASE.md).

## ID-Migration – 03.12.2026

Die bereits beschlossenen Kinderclient-IDs D11 (arm64/Trixie), D12 (Imager/Bash) und die Kinderclient-Tests T21 (Grundinstallation), T22 (Ressourcenreserve) bleiben unverändert. Die kollidierenden Android-Einträge erhalten neue, bislang unbenutzte IDs:

| Alte Android-ID | Neue ID | Bedeutung |
|---|---|---|
| D11 | D17 | Kotlin/Compose, API 29, WebRTC |
| D12 | D18 | Nutzerinitiierter Foreground Service |
| T21 | T37 | Heartbeat-/ACK- und Zustandslogik |
| T22 | T38 | Android-Hintergrundalarmierung/Doze |

Alle anderen IDs bleiben unverändert; ältere Git-Commits, PRs und historische Changelog-Einträge sind im jeweiligen Kontext zu lesen. Neue IDs projektweit im Register und Testplan prüfen, auch bei parallelen Aufgabenbranches. Keine Änderung des Entscheidungsstatus durch Umnummerierung.

## D19 – 03.12.2026 (vorgeschlagen)

Separates Alpha-2-Laborprofil über WSS/TLS 1.3 mit gegenseitiger Zertifikatsauthentifizierung, individueller Labor-PKI und Peer-Pins; lokale DNS-SD-Erkennung, kein Relay. Alternative: direkt vollständiges Ed25519-/WebRTC-Pairing, höhere Abhängigkeit von noch offenen Sicherheitsentscheidungen. Laborprofil ermöglicht frühe reale WLAN- und Alarmtests; PKI-/Android-Interop und TCP-Head-of-Line-Risiko prüfen. Keine Wiederverwendung des APK-Schlüssels und kein Ersatz für Produkt-Pairing. [Spezifikation](NETWORK_SECURITY_ALPHA2.md), T39–T44; nicht implementiert/getestet.

D19 Teilimplementierung: Simulator und Android-Codec/Labor-PKI/WSS-Transport vorhanden; WLAN-Bindung mit manueller IPv4, Discovery und Produktidentitäten offen. Entwurfsstatus unverändert; T39–T44 keine vollständige Abnahme. [Android-WSS-Labor](ANDROID_NETWORK.md).

## Externer Relay – Implementierungsvorschlag (03.12.2026)

Zu D07/O06/O12: ein gemeinsames Image (Debian Slim, aiohttp und coturn) statt zweier Container, statische Labor-ACL und flüchtige Sitzungen. Host-Netz für TURN als Vorschlag, dedizierte VM/Firewall nötig. GHCR-Workflow manuell. Keine neue verbindliche Sicherheitsentscheidung; Produkt-Pairing, Wire-Vertrag und Testfreigabe offen. [Details](../server/README.md).

## Ergänzung 04.12.2026 – R20 (Nutzeranforderung)

Bestätigtes Ziel: gesunden Audio-/Videopfad bei isoliertem Ausfall des anderen Pfads nicht abschalten. Technische Vorschläge (noch nicht beschlossen): DEGRADED, kontinuierlicher Rückfallstream, getrennte IPC-v3-Freigaben, unabhängige Recovery mit Backoff. Alternative nur ereignisgesteuerter Restpfad birgt Überwachungslücken bei Verlust der anderen Erkennung. D05/D06/D09 betroffen, keine Änderung der bisherigen ID-Vergabe. Details CHILD_MEDIA_RESILIENCE.md. Nicht implementiert/getestet.

Implementierungsstand: lokale R20-Stufe 1 implementiert und in den definierten Hardware-Kurztests A–D getestet. Kontinuierlicher lokaler Rückfall erprobt, IPC v3 und produktive Freigabe offen. Vorschlagsstatus der übrigen technischen Entscheidungen unverändert.

R20-Stufe 2: lokale IPC-v3-Implementierung mit 165 Softwaretests je Python-Version und Hardware-Kernprüfungen in beiden Ausfallrichtungen erprobt, einschließlich Totalausfallstatus und IPC-Reconnect. Keine Änderung des Vorschlagsstatus der technischen Entscheidungen; unabhängige Medien-Recovery und produktive Freigabe offen.

R20-Stufe 3, Umsetzungsvorschlag: Recovery-Labor mit explizitem IPC v4 statt inkompatibler Änderung an v3; generationsgebundene Freigabe, fünf Versuche 1/2/4/8/16 s, Budgetreset nach 60 s, BLOCKED bei unsicherer Freigabe, Recovery-Hold gemäß hold_seconds. Implementiert auf Aufgabenbranch; technische Laborparameter weiterhin vorgeschlagen, Zielhardwaretests offen. Keine neue verbindliche ID oder Produktfreigabe. CHILD_RECOVERY.md.

R20-Stufe 3: Hardwareteilprüfung A und B aus Standby erfolgreich, reale Xrun-Recovery und Backoff 1/2 s erprobt, Ergänzung B aus ACTIVE offen. Technische Laborwerte bleiben vorgeschlagen; keine neue Entscheidung oder Betriebsfreigabe.

### Relay-Zielarchitektur – 05.12.2026

Beschlossen durch Nutzer: Veröffentlichung des externen Relay-Servers ausschließlich für linux/amd64; ARM64-Build und entsprechende Server-Laufzeittests entfallen. Kein ARM-Server vorhanden. D11 (arm64-Kinderclient), mobile Clients und Protokolle bleiben unverändert. Kein neuer Hardwarebeschluss und keine Produktfreigabe.

R20-Stufe 3, 05.12.2026: Ergänzung B aus ACTIVE einschließlich VOX während Wiederanlauf und normalem Nachlauf bestanden; lokale Recovery-Kernprüfungen abgeschlossen. Laborparameter bleiben vorgeschlagen; keine Produktfreigabe.

R20/D4.3 – 05.12.2026: Nutzer hat Übernahme der dynamischen initialen Startkoordination als Recovery-Standard freigegeben. Erprobte Parameter 4 s Timeout und 80 ms ALSA-Puffer bleiben unverändert, Vergleichsvarianten erhalten. Implementiert auf Aufgabenbranch; Regression des neuen Defaults offen. D4b-Stressbefund, Produktvalidierung und native gemeinsame Fehlerdomäne offen. Keine neue globale Entscheidungs-ID. CHILD_MEDIA_DIAGNOSTICS.md.

D4.3 Software-CI 47560755541 für Commit 9eac47d bestanden: je 229/229 Tests unter Python 3.11 (18,97 s) und 3.13 (18,62 s), Ruff-Lint und Formatprüfung erfolgreich (67 Dateien). Vier zusätzliche Testfälle gegenüber 225, einschließlich Default-Timeout-Validierung und Recovery-Integration ohne Diagnose. Zielhardware-Regression des neuen Defaults bleibt offen. Kein Merge/Release/Deployment oder Produktfreigabe.

D4.3 Hardware-Regression am 05.12.2026 bestanden: fünf reguläre Recovery-Starts mit implizitem dynamischem Standard ohne Diagnose, 5/5 motion_healthy, Media MONITORING Median 5,188 s, Core 5,272 s, beide Generationen 1, kein Xrun/Recovery, IPC epoch 1 bis regulärem Testende, Cleanup laut Skript bestätigt, 10/10 Throttling 0x0. Keine periodischen Metriken; Encoder durchgehend OFF. D4b-Stressbefund bleibt offen; Startdiagnose im vorgesehenen Umfang abgeschlossen, D5 folgt. Keine Produktfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D5 (06.12.2026): 6 Teiltests bei -55 dBFS/50 cm, alle Media Exit 0, kein Xrun/Recovery, vollständiges Cleanup, 10556 H.264-Frames; D5a bestanden, D5g technische Dauerlast bestanden (24,998 fps), Ereignistrennung D5b/c/d/e teilweise bzw. nicht eindeutig (vorzeitiger HOLD und zusätzliche Motion). Gezielte Wiederholung nach IDLE/OFF und kontrollierter Umgebung empfohlen. Nutzerentscheidung: -55 dBFS beibehalten, keine -57-Vergleichskalibrierung; D5f nicht ausgeführt, Empfindlichkeits-/Fehlalarmnachweis offen und spätere Anpassung bei Bedarf. Keine Code-/Konfigurationsänderung, keine Betriebsfreigabe. CHILD_MEDIA_DIAGNOSTICS.md.


Nutzerentscheidung 06.12.2026 – D5 vorläufig beendet: Die beobachtete technische Encoderstabilität genügt für die Fortsetzung der Entwicklung. Keine Wiederholung D5b/c/d/e (D5.2) oder D5f in dieser Phase. Bestehende Motion-Parameter und lokal konfigurierte VOX-Schwelle -55 dBFS unverändert; Anpassung der Auslöseempfindlichkeit bei Bedarf anhand späterer praktischer Erfahrungen nach sicherer Produktvalidierung. D5a und technische D5g-Lastprüfung bestanden; übrige Ereignisprüfungen behalten ihren tatsächlich erreichten Teilstatus, Empfindlichkeits-/Fehlalarmnachweis zurückgestellt, nicht bestanden erklärt. R09/R10/R20 unverändert, keine vollständige Abnahme oder Einsatzfreigabe. Nächster Entwicklungsschritt D6 (IPC-/Recovery-Randfälle), danach D7/D8. Nur Dokumentation; keine Code-/Konfigurationsänderung, kein Merge/Deployment.

## Ergänzung 07.12.2026 – R21 / D08

Status: R21 durch Nutzer bestätigt, bisheriger Vorschlag D08 (ein aktiver Zuschauer je Kamera) verworfen als Zielarchitektur. Ein-Empfänger-Laborstufen bleiben als Zwischenschritte zulässig, erfüllen aber R21 nicht. Vorschlag: eine gemeinsame lokale Erkennung und möglichst ein gemeinsamer H.264-/Opus-Encoding-Pfad mit zwei unabhängigen autorisierten Medien- und Kontrollsitzungen. Alternativen und Ressourcenbedarf auf dem Zielgerät prüfen; konkrete GStreamer-/WebRTC-Topologie, Sitzungslimits, App-Kombinationen und Konfliktregeln noch nicht beschlossen. Keine Implementierung oder Abnahme.

## R22–R24 – Nutzerentscheidung 07.12.2026

Beschlossen für die aktuelle Entwicklung: R22 Fernkonfiguration über einen sicher gekoppelten berechtigten Elternclient (auch Android als Konfigurationsoberfläche) und R23 physisch aktivierbares BLE-Setup. Übernommen werden die gemeinsame Konfigurationsverwaltung, validierte revisionsbasierte Änderungen, atomare Übernahme/Rollback, BlueZ/BLE-GATT, vorhandene Pairing-Taste ab 8 s, 120 s Anmeldefenster, max. 10 min aktive Setup-Sitzung, eine administrative BLE-Sitzung, authentifizierte Verschlüsselung. Detailfragen (Rollenmodell, konkretes Authentifizierungsprotokoll, Wire-Format, LED-Muster, Ressourcen) bleiben offen und sind vor Implementierung zu spezifizieren bzw. zu prüfen. Keine neue GPIO-/Hardwareentscheidung nötig.

R24 Captive-Portal-WLAN wird ausdrücklich als spätere Erweiterung zurückgestellt, nicht verworfen. Keine Portal-Implementierung, kein Portal-Spike und keine Portal-Abnahme in der aktuellen Phase. Varianten bleiben in CONFIGURATION_PROVISIONING.md erhalten. DIRECT und lokaler Betrieb ohne Internet bleiben unverändert Pflicht. Keine Implementierung oder Tests dieser neuen Funktionen.

## Android-UI – Nutzerentscheidung 07.12.2026

APP-R01–APP-R07 beschlossen: drei untere Navigationspunkte, Liste/Raster, Kinderclient-Einstellungen in Detailansicht, Kopplung über App-Einstellungen, Statusfarben, Ereignisprotokoll, keine ROI-Einstelloberfläche im MVP. APP-R08 beschlossen als plattformabhängiges Ziel: aktuelles Kamerabild in Bewegungs-/Geräuschbenachrichtigung auf dem Sperrbildschirm, Machbarkeit offen. APP-R09 beschlossen als zukünftige Erweiterung: ereignisbezogene Videoaufnahmen mit gleicher Aufbewahrungsdauer wie Ereignisprotokoll. R18 bleibt gültig. BigPictureStyle, Aktualisierungsintervall, Freigabeoptionen, Speicherort, Verschlüsselung, Tonaufzeichnung und konkrete Aufbewahrungsfristen bleiben technische Vorschläge/offen; keine Änderung des Wire-Vertrags. R21–R24 unverändert. Siehe [APP_REQUIREMENTS.md](APP_REQUIREMENTS.md). Keine Implementierung oder Abnahme.

D8d.2 (07.12.2026, Nutzerentscheidung): H.264 vor Opus bei gemeinsamem Start, danach einmalige GStreamer-Vorinitialisierung (GI/init_check/Plugin-Laden, keine Pipeline oder PCM). Video bei Vorbereitung/Fehler weiterhin verfügbar, keine neue Freigabe bei unbestätigter Vorbereitung. Separates Vorbereitungsbudget 5 s, alle bisherigen Encoder-/Frische-/Lease-/Puffergrenzen unverändert. Softwaretests und Hardwarevergleich, Details CHILD_IPC_V5.md. Keine Produktfreigabe.


### Nutzerentscheidung D8e.1 – Erststartoptimierung zurückgestellt (07.12.2026)

Beim Einschalten ist der Nutzer ohnehin beim Kind; eine kurze Verzögerung bis zur vollständigen Überwachungsbereitschaft wird akzeptiert. Die vorgeschlagene Vorverlegung der GStreamer-Vorinitialisierung und weitere Erststartoptimierungen werden vorerst zurückgestellt. Der beobachtete H.264-PTS-Fehler und die Unterbrechung von 1,829 s bleiben dokumentiert; D8e.1 bleibt teilweise bestanden, nicht nachträglich als fehlerfrei abgenommen. Keine Abschwächung der Fehler-/Bereitschaftsanzeige, PTS-/Frische-/Lease-Grenzen, Recovery oder der Anforderungen im regulären Betrieb. D8e.2 bestanden, D8e.3 fortsetzen.


### Nutzerentscheidung 08.12.2026 – Betriebsdauer und D8e.6

T18 (72-h-Dauerlauf) entfällt auf ausdrücklichen Nutzerwunsch; die ID wird nicht erneut vergeben. Keine feste 72-h-Abnahme auch in abgeleiteten Integrations-/Relay-/Android-Prüfungen; übrige Funktions-, Sicherheits-, Akku- und Nachtprofilprüfungen bleiben unverändert. D8e.6: zweistündiger beaufsichtigter lokaler Entwicklungsdauerlauf bei natürlicher Haushaltslast; keine externe oder künstliche Reizerzeugung, keine feste Ereignisanzahl. Keine neue verbindliche Mindestbetriebsdauer oder Produktfreigabe.


### Nutzerentscheidung 08.12.2026 – Kamerabildfeld (R01, D9)

Ein möglichst großer unverzerrter Bildausschnitt hat Vorrang vor festem Full-HD-Format (1920×1080); Auflösung und Seitenverhältnis dürfen davon abweichen. D9a prüft den vollständigen IMX219-Modus 1640×1232 mit 2×2-Binning bei 25 fps und hardwarebeschleunigtem H.264. Bevorzugte Ausgabe 1640×1232, technische Rückfalloption 1440×1080; bisherige 1920×1080-Ausgabe nur Testreferenz. Auswahl einer festen Auflösung nach Hardwarevalidierung. D9b (konfigurierbare Bildausschnitte/Auflösungen, auswählbare Kameraprofile) auf ausdrücklichen Nutzerwunsch gestrichen, keine Implementierung. D9c–e bleiben geplant. R22/R23 und übrige Anforderungen bleiben unverändert; keine neue Fernsteueroption für Auflösung/Zoom. Keine Laufzeitänderung oder Freigabe.


### Nutzerentscheidung 09.12.2026 – DEGRADED-Alarm und D9d

Bei einem bestehenden DEGRADED-Zustand löst der Elternclient den zugehörigen aktiven Medienfehleralarm erst aus, wenn der Zustand mindestens 1,000 s ununterbrochen anhält. Die Regel betrifft nur diesen Alarm, nicht die unmittelbare wahrheitsgemäße Statusanzeige, Diagnose, Ereignisbenachrichtigung, Medienfreigabe, Recovery oder andere Fehler-/Verbindungs-/Akku-Alarme. Keine Lockerung von Frische-, Lease- oder Authentifizierungsgrenzen.

Umsetzungsvorschlag: gleicher Alarmfilter für dedizierten Elternclient und Smartphone-App, getrennt je Kinderclient/Sitzung, monotone Zeit ab erstem gültigen DEGRADED-Status; Wiederholungsmeldungen starten den Timer nicht neu, bestätigte Erholung vor 1 s löscht ihn, getrennte Phasen nicht addieren, Sitzung/boot_id-Wechsel verwerfen alte Timer. Unbekannter/veralteter Status ist nicht gesund und folgt der eigenständigen Verbindungs-/Fehlerlogik. Statuswechsel zeitnah übertragen und an der Alarmgrenze hinreichend aktuelle gültige Zustandsinformation sicherstellen; reine Stille beweist kein fortbestehendes DEGRADED. Bei zu langsamer Statusübertragung muss die zuverlässige Unterdrückung kurzer Phasen geprüft werden. Keine Wire- oder Laufzeitänderung in diesem Schritt.

D9d (H.264-Stoppoptimierung einschließlich möglicher Statusentkopplung) zurückgestellt, nicht als behoben bewerten. D9e gezielte lokale Regression zuerst; kein erneuter identischer D8e.6-Dauerlauf ohne Befund. D8e.6 teilweise bestanden, frühere Opus-Startauffälligkeit offen. T18 bleibt entfallen. Siehe CHILD_CAMERA_D9.md.

## Lizenzmodell – Nutzerentscheidung 10.12.2026

Beschlossen: GPL-3.0-or-later für eigenen Softwarecode, AGPL-3.0-or-later für eigenen Relay-/Signaling-Server, CC-BY-SA-4.0 für eigene Dokumentation. Kommerzielle Nutzung durch Dritte zulässig. Fremdkomponenten behalten ihre Lizenzen. Geltungsbereich siehe COPYRIGHT.md; Inventar, SBOM/CI und offene Freigabepunkte siehe LICENSING.md. Rechteinhaberschaft, vollständige transitive Lizenzprüfung, H.264-Patentrechte und AGPL-Quellcodeangebot vor externer Weitergabe/Betrieb klären. Keine Hardwarelizenz festgelegt. Kein Release, keine Änderung der Repository-Sichtbarkeit oder Laufzeitlogik.

10.12.2026 – Nutzerentscheidung: Für A3b kein separates/isoliertes WLAN und kein Verzicht auf Internetzugang voraussetzen. Normales Heim-WLAN; direkte private IPv4-Route und mTLS-/Pin-Prüfungen, UDP-Host-ICE, SDP-/RTCStats-Paarprüfung unverändert. Kein Standardnetz zulässig bei bestätigter WLAN-Route ohne konkurrierenden Mobilfunk; Mobilfunk im Hintergrund zulässig wenn WLAN Standardnetz. Anderes Standardnetz, VPN, Ethernet, weitere Internet-Netze und unbekannte konkurrierende Capabilities bleiben vorläufig gesperrt. Keine Garantie vollständiger nativer Socketbindung, keine echten Medien im Labor, kein externer ICE-Server. Netzwechsel abbrechen; vor echter Medienfreigabe getrennte Sicherheitsprüfung. Alpha 6, PR #49; Ursache des bisherigen A3b-Fehlers weiterhin nicht sicher nachgewiesen. Geräteprüfung offen.

15.12.2026 – Nutzerentscheidung zur D10c-Teststrategie: Loopback-WebRTC-Hardwaretestreihe nach Test 5 beenden; weitere IPC-v5-Runtime-Transporttests mit dem vorhandenen Android-Laborempfänger durchführen. Loopback als isoliertes Diagnosewerkzeug erhalten (Vorschlag), kein weiterer Optimierungsauftrag. Sicherheits-, Frische- und Queue-Grenzen unverändert. Vorgehen vorgeschlagen: zunächst kontinuierlicher authentifizierter Vergleichstest mit Runtime-Quellen, danach explizit statusgestützter Ereignismodus. Anbindung und Abnahme noch offen; siehe CHILD_WEBRTC_D10.md.
