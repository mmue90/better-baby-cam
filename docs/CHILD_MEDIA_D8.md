# D8 – Feinere Medienfehlerisolation und Opus

Stand 06.12.2026: Entwurf auf separatem Aufgabenbranch, Basis PR #33 (2c9dd88). D7 technisch abgeschlossen, formaler Runner-Nachweis unvollständig. Keine Produktfreigabe. Die folgenden Architekturdetails sind Vorschläge, keine neuen verbindlichen Entscheidungen. Bestehende Anforderungen R06/R07/R08/R09/R10/R18/R19/R20 bleiben unverändert.

## 1. Ist-Zustand und Ziel

- VideoDomain besitzt Kamera, AnalysisWorker und StreamController. AnalysisWorker meldet auch Kamerafortschritt; Queue-Überlauf/Detektorfehler und Encoderfehler landen derzeit im selben verriegelten MediaHealth. StreamController.start verlangt MONITORING der Analyse. RecoveryPath startet bei Pfadfehler die gesamte Domäne neu.
- AudioWorker liest ALSA und berechnet VOX im gleichen Thread. AudioDomain meldet Fortschritt der Analyse; eine tatsächliche Audioausgabe fehlt. Audiofreigabe in IPC v4 ist nur logisch.
- RecoveryBridge bindet Freigaben an Lease, Epoch und Pfadgeneration. Core unterscheidet nur den Gesamtzustand der zwei Medienpfade. Diesen getesteten Modus unverändert erhalten.

Ziel: Ein Detektorfehler darf eine nachweislich gesunde Quelle und einen gesunden, ausdrücklich freigegebenen Encoder nicht abschalten. Ohne funktionsfähige Ereigniserkennung kontinuierlicher lokaler Rückfall, soweit Übertragungsfähigkeit und Freigabe nachgewiesen sind. Encoderfehler darf die Quelle/Analyse nicht unnötig neu starten. Unsichere Hardwarefreigabe oder gemeinsame native Blockade dürfen niemals als isolierter, sicher beherrschter Fehler deklariert werden.

## 2. Vorgeschlagene Struktur

Audio: einzige ALSA-Quelle (zunächst validiertes arecord, S32_LE Stereo/48 kHz, expliziter Kanal, 960 Samples/20 ms, 80 ms Puffer) -> unabhängiger Quellenfortschritt -> begrenzte getrennte Übergaben an VOX und Opus. Keine zweite Mikrofonöffnung. VOX behält bisherigen Pegel und Zeitparameter. Video: einzige Kamera (1080p25) -> Kamerafortschritt unabhängig vom Lores-Detektor -> Lores-Analyse 10 Hz; H.264-Hardwareencoder weiterhin derselben Kamera zugeordnet. Native Kameraoperationen nur aus dem Steuerthread. Keine Blockade des Capture-Callbacks durch Analyse/Encoderverbraucher.

Pro Komponente: Zustand, Fehlerursache, Generation, beobachteter Fortschritt und Alter, Wiederanlaufbudget. Encoder OFF ist regulärer Standby, nicht Fehler. Start-/Stoppübergänge explizit. Neue Quellgeneration invalidiert abhängige Komponenten und alte Daten; Analyse- oder Encoderneustart allein invalidiert nicht automatisch gesunde Quelle oder anderes Medium. Keine Freigabe auf Basis alter Zähler. Bei Analysefehler Ereignis unbekannt (null), nicht false. Komponentenfrische aus tatsächlich verarbeitetem Material; nie synthetische Gesundheit.

| Fehler | Sollreaktion unter gültiger expliziter Freigabe |
|---|---|
| VOX | PCM-Quelle bleibt aktiv; kontinuierlicher Rückfall mit gesundem Video und, sobald implementiert, Opus; VOX getrennt wiederanlaufen lassen |
| Motion | Kamera und gesunder H.264-Pfad bleiben aktiv; Motion getrennt wiederanlaufen lassen |
| H.264 | Videoausgabe aus, Kamera/Analyse soweit sicher weiter; Audio verfügbar; Encoder getrennt bereinigen/reinitialisieren |
| Opus | Audioausgabe aus, ALSA/VOX soweit sicher weiter; Video verfügbar |
| Quelle | Abhängige Analyse/Encoder invalidieren; anderes Medium erhalten; Wiederöffnung nur nach sicherem Cleanup |
| Lease/IPC/Auth/Stop | Beide Ausgaben sperren, auch bei gesundem Rückfall; lokale Analyse soweit sicher weiter |
| Unklares Cleanup / gemeinsame native Blockade | Keine konkurrierende Wiederöffnung; betroffene gemeinsame Fehlerdomäne sperren, Fehler melden; externe Watchdog-Architektur später |

## 3. Schnittstellen und Speicher

IPC v4 kann Analysefehler derzeit nicht von Quellen-/Encoderfehlern unterscheiden und darf nicht stillschweigend neu interpretiert werden. Vor Integration eines neuen Recovery-Modus eine explizit versionierte Status-/Freigabeschnittstelle spezifizieren (Kandidat v5, noch nicht beschlossen). Strikte Schemas, Epoch, Quell-/Encoder-Generation, frische Statusdaten und OFF-Abgleich beibehalten; keine Freigabe durch bloßes Vorliegen neuer Daten, kein Downgrade. Kein READY und keine Netzwerkautorisierung im Labor. Die bestehenden v1–v4 Modi bleiben als Regression/Referenz erhalten.

PCM-Kandidat: pro Übergabe maximal vier 20-ms-Monoblöcke (4 × 3840 Byte = 15 KiB reine PCM-Nutzdaten je Queue); Puffergröße ist Vorschlag und muss gemessen werden. Nicht blockierende Übergabe aus Capture, Encoder-Push nur im separaten Consumer, expliziter Überlauf-/Lückenfehler des betroffenen Consumers, keine stille Nacharbeitung oder Wiedergabe alter Blöcke nach Widerruf. Keine unbeschränkte interne GStreamer-Queue. Quellgeneration und fortlaufende Sampleposition, PTS aus Samplezähler für lokale Tests; arecord-Pipe hat keine Hardware-Capture-Zeitstempel. Echte AV-Synchronität separat validieren. Puffer bei Stop, Lease-Verlust und Generationswechsel leeren bzw. invalidieren; keine Aufzeichnung und kein Netzwerk-Sink.

Opus-Kandidat: appsrc (S32LE, mono, 48 kHz) -> audioconvert -> S16LE -> opusenc (32 kbit/s, 20-ms-Frames) -> lokaler begrenzter RAM-Verbraucher. Die GStreamer-Dokumentation bestätigt S16LE/F32LE am opusenc-Eingang und die Blockiersemantik von appsrc; ein blockierender Push darf deshalb nicht im Capture-Thread stattfinden. Vor Produktionsintegration sind reale PCM-Skalierung, Pipeline-Busfehler, PTS, Ressourcen, Start/Stopp und vollständiges Cleanup zu prüfen. Referenz: https://gstreamer.freedesktop.org/documentation/opus/opusenc.html ; https://gstreamer.freedesktop.org/documentation/app/appsrc.html ; https://gstreamer.freedesktop.org/documentation/application-development/advanced/pipeline-manipulation.html .

## 4. Arbeitspakete (Vorschlag, keine neue globale Test-ID)

- D8a: Ist-Analyse, Architektur-/Schnittstellenentwurf; GStreamer/PyGObject/Opus-Verfügbarkeit und synthetischer Codec-Rundlauf lokal prüfen (scripts/check_d8.sh). Kein Mikrofon-/Kamerazugriff. Implementierung der Runtime noch offen.
- D8b: getrennte Quellen-/Analyse-/Encoder-Gesundheit, begrenzte Übergaben und selektive Recovery; zunächst deterministische Softwaretests mit Fake-Clock, simulierten Quellen und getrennten Fehlern. Keine Hardware-Reopen ohne Nachweis.
- D8c: versionierte lokale IPC-Freigaben und Core-Entscheidung für teilweise gesunde Medien; Lease-/Epoch-/Generation-/Frische-Regression; kontrollierte Hardwaretests für Motion-/VOX-/H.264-Fehler, normale Start-/Nachlauf-Regression (A/B).
- D8d: tatsächliche lokale Opus-Kodierung aus derselben ALSA-Quelle, keine zusätzliche Hardwareöffnung; synthetische und echte PCM-Tests mit RAM-Verbraucher, keine Netzverbindung.
- D8e: Encoderstart/-stopp, Busfehler/Überlauf, Opus-Ausfall bei aktivem H.264 und umgekehrt, unabhängige Recovery, IPC-Widerruf, kein Weiterreichen alter Blöcke; Ressourcen und wiederholte Starts. Erneuter Dauerlauf nach Integration.
- Danach: tatsächliche gemeinsame Zeitbasis, AV-Synchronität, authentifiziertes WebRTC und unabhängige Elternclient-Alarme. Produktabnahme getrennt.

D8a Entwurf erstellt; Preflight-Skript bereitgestellt, Zielhardwareausführung offen. Keine Änderung der Laufzeitimplementierung, Hardware, Konfiguration, IPC v4 oder Health-Grenzwerte. D8b erst nach Erläuterung der vorgeschlagenen Architektur und Absicherung der Basis. Branch basiert auf PR #33 vor Merge; nach dessen Merge (insbesondere Squash) Basis auf main abgleichen, keine unfreigegebene Änderung an main.


## 5. D8a – Zielhardware-Vorabprüfung (06.12.2026)

Nutzerlog preflight.log, 20:27:03 +01:00: GStreamer 1.26.2 sowohl PyGObject als auch gst-launch. Alle sieben benötigten Elemente appsrc, appsink, audiotestsrc, audioconvert, opusenc, opusdec, fakesink vorhanden. Synthetischer S32LE-Monopfad mit 48 kHz, 100 × 960 Samples (2 s), S16LE-Konvertierung, Opus-Zielbitrate 32000, Framedauer 20 ms, Decoder und fakesink. PLAYING, EOS, NULL und abschließende Erfolgsmeldung vorhanden; keine sichtbare Fehlermeldung. Gst-launch-Ausführungszeit 0,227489786 s (nach Preroll, ohne Echtzeittaktung). Kein Nachweis der realen PCM-Skalierung, Codec-Latenz, Paketanzahl, AV-Synchronität, Ressourcen im AV-Betrieb oder appsrc/appsink-Datenübergabe. D8a im vorgesehenen synthetischen Umfang bestanden.

PR #33 in main gemergt (49c7fbb); Vergleich mit 2c9dd88 ohne Dateidifferenz. D8-Branch nicht destruktiv mit main abgeglichen. D8b beginnt mit isolierten, noch nicht in die Laufzeit eingebundenen Komponentenbausteinen. Kein Deployment.


## 6. D8b.1 – isolierte Komponentenbausteine (06.12.2026)

Implementiert in 00d6c2f (PR #34, Entwurf gegen main):
- ComponentGeneration bindet Quell- und Komponentengeneration (positive Ganzzahlen, jeweils im Kontext einer konkreten Komponente). ComponentHealth ist ein eigenständiger verriegelnder Fortschrittsmonitor pro Generation; STARTING bis tatsächlich beobachtetem initialisiertem Fortschritt, HEALTHY bei frischer Beobachtung, FAILED bei Stale/Startup-Timeout/ungültigem Zeitstempel/Initialisierungsreset oder explizitem Fehler. Alte Generationsmeldungen werden abgelehnt, keine Wiederbelebung derselben fehlerhaften Instanz. Konfigurierbare Prüfzeiten für den Baustein; keine Änderung der bisherigen Laufzeitgrenzen.
- PcmBlock: unveränderliche S32LE-Monodaten, exakt 960 Samples/3840 Byte, Quellgeneration und Sampleposition, ganzzahliger PTS aus Sampleposition/48 kHz. Kein Hardware-Zeitstempel. PcmHandoff: getrennte Queue je Verbraucher, max. vier Blöcke (15 KiB reine Nutzdaten, 80 ms), kein Warten auf freien Platz. Kurzer Lock für konsistente Queue-Operationen, keine Codec-/Hardwareoperation im Lock. Überlauf oder Sequenzlücke löscht Queue und verriegelt Fehler; andere Queue unberührt. Close leert Queue, alte Token/Quellgenerationen nicht akzeptiert. Bereits entnommene Daten müssen im späteren Ausgabe-Gate separat invalidiert werden. Kein Nachweis einer harten Echtzeitgrenze.
- 18 neue parametrisierte Softwaretestfälle für Initialisierung, Stale, Zeitstempel, Generation, isolierte Fehler, FIFO/PTS, Überlauf, Sequenzfehler, Close und Datenformat.

CI 47691912893: Python 3.11 257/257 (18,68 s), Python 3.13 257/257 (19,51 s); Ruff-Lint bestanden, 70/70 Dateien formatiert. Bestehende 239 Tests ebenfalls bestanden. Keine echte Hardwareaufnahme in den neuen Tests. Diese Bausteine sind noch nicht in AudioWorker/VideoDomain integriert; selektive Laufzeit-Recovery, gemeinsame Quellen-/Komponentenkoordination, Encoder-OFF-Zustand, Ausgabe-Gate einschließlich in-flight-Puffer, neue IPC-Spezifikation und tatsächliche Opus-Datenweitergabe offen. Keine Änderung an IPC v4, bestehender Laufzeitkonfiguration, Freigaben oder produktiver Betriebsbereitschaft.

Nächster Schritt D8b.2: PCM-Quellen-/Verbraucher-Lebenszyklen in einem getrennten lokalen Laborpfad integrieren, VOX und Quellfortschritt unabhängig, selektiven Wiederanlauf mit bestätigtem Cleanup und simulierten Fehlern prüfen; anschließend Kamera/Analyse/H.264 getrennt und D8c. Keine Neuinstallation auf Pi für D8b.1 nötig.


## 7. D8b.2 – getrennte Audioquelle und VOX (06.12.2026)

Implementierung als eigenständiger lokaler Python-Laborbaustein audio_components.py, noch nicht in babycam-media/IPC v4 oder einen neuen CLI-Modus eingebunden. AudioSourceWorker ist alleiniger Besitzer der ALSA-Quelle (bestehende AlsaCapture, 80 ms, 20-ms-Blöcke, expliziter Kanal); AudioHealth prüft weiterhin Fortschritt und konstante Blöcke, ComponentHealth überwacht die Quelle unabhängig. Kein Detektoraufruf im Capture-Thread. VoxWorker verarbeitet dieselben unveränderlichen Monoblöcke in einem eigenen Thread mit unverändertem SoundDetector und konfigurierter Schwelle. PcmHandoff besitzt zusätzlich eine Condition für zeitbegrenztes Warten des Verbrauchers, Benachrichtigung bei Daten/Fehler/Close; Capture wartet nicht auf freie Plätze. Keine zweite Mikrofonöffnung, kein Encoder, kein Netz, keine Medienaufzeichnung.

AudioComponents nutzt zwei getrennte RecoveryPath-Instanzen mit den bereits getesteten 1/2/4/8/16-s-Backoffs, 60-s-Budgetreset und 6-s-Cleanup-Grenze. Adapter HEALTHY→MONITORING ausschließlich für bestehenden Supervisor, keine IPC-Semantikänderung. Isolierter VOX-Fehler/Überlauf: nur VOX neu starten, Quelle und Quellgeneration erhalten. Quellfehler: alte Queue sofort schließen, keine gültigen VOX-Ereignisse; Quelle nur nach Threadende und bestätigtem Kontext-Cleanup wieder öffnen. Neue Quellgeneration erhält einen eigenen VOX-Lebenszyklus; alte VOX-Instanz muss zuerst beendet und freigegeben sein. BLOCKED bei unbestätigter Freigabe bleibt verriegelt; eine blockierte VOX-Instanz hindert nicht die sichere Quell-Recovery, jedoch jeden weiteren VOX-Start. Kein tatsächlicher Opus-Pfad oder IPC-Ausgabe-Gate vorhanden; in-flight-PCM wird nach beobachtetem Stop/Fault nicht als gültiges Ereignis übernommen. Supervisor-Aufrufe in einem Steuerthread, keine harte Echtzeitgarantie. AudioHealth/Komponenten-Limits im Labor bleiben 1 s Fortschritt und bestehende konfigurierbare Initialisierungszeit. Kein VOX-Parameterwechsel, kein Eingriff in getestete v4-Laufzeit.

Neue Tests in test_audio_components.py (11 Fälle einschließlich Parametrisierung): echte Worker-Threads, synthetische PCM-Quelle und realer VOX-Algorithmus (Warmup/Aktivierung), Detektorfehler mit unveränderter Quellgeneration, Überlauf bei blockiertem Detektor und BLOCKED-Latch, Quellfehler mit Generationswechsel, unsicheres Cleanup/Öffnungsfehler, VOX-Initialisierungsfehler und Budgeterschöpfung, neuer Quellworker bei noch blockiertem altem VOX, Queue-Wakeup. Fake-Clock nur für Recovery-Backoff; reale monotone Uhr für Worker-Fortschritt. CI-Ergebnis separat im PR dokumentieren, erst nach tatsächlicher Ausführung als bestanden werten. Keine Zielhardwareprüfung oder Produktfreigabe. Nächster Schritt D8b.3 (Kamera/Motion/H.264) nach Prüfung der Softwaretests.
