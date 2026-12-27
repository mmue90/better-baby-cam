# Offene Aufgaben

[I4.6.12](I46_TESTPLAN.md) auf Zero 2 W und Android 0.2.8 prüfen. Messvergleich, Kamera-/ALSA-Start, ICE-Sichtbarkeit, Kontrollabbrüche, Widerruf, zwei Empfänger und Dauerlauf offen.
[UPS-2](UPS_TESTPLAN.md) Stromrichtung, Netzschätzung, Kennlinie unter Last und geordnetes Herunterfahren am Prüfstand validieren. UPS-1 Übertragung, Ausfallwarnung und Wiederanlauf bestätigt.


[I4.6 – WebRTC-Bereitschaft](I4.md#i46--webrtc-bereitschaft-und-schneller-ereignisstart) als [Laborprofil](I46_TESTPLAN.md) integriert. C2/C3 erneut prüfen, danach Sperren, R20/R21 und Dauerverbrauch auf beiden Geräten validieren. Latenzvorschläge prüfen und bei gemessenen Ressourcenproblemen weitere Komponenten nativ in C umsetzen.

[I4.5.1 bis I4.5.6](I45_TESTPLAN.md) I4.5.1 separat funktional bestanden. A/B/C1 auf Android bestanden. C2/C3 fehlgeschlagen. Native Wiederholung einschließlich PCM-Überläufen, H.264-Stoppzeiten und Sitzungswechseln offen. R20 und R21, Neuaufbau bei langen Ereignissen, Latenz, thermische Daten und 8-h-Test offen.

[I4.3.1](I4.md) im Kurztest bestanden. I4.4 A–G mit Android 0.2.1 bestanden, F zweimal. Kurzen Sitzungsabbruch (1,264 s) im Dauerlauf verfolgen. I4.3 mit funktionierender Alarmierung und Wiederherstellung, falscher Core-Meldung während Media-Ausfall. I4.2.1 auf Pi und Android 0.2.0 bestätigt. I4.1.1 wiederholt. I2.3.1 und I2.4 lokal bestanden. Kalibrierung später über die App gemäß R22/R23. Offen bleiben Alarmvalidierung im Dauerlauf, Ereignisverlauf, Medienfreigabe, geplanter Stopp und Hardware-Watchdog.

  -----------------------------------------------------------------------------------------------------------------------------------
  ID                Priorität         Aufgabe                                                                       Status
  ----------------- ----------------- ----------------------------------------------------------------------------- -----------------
  O01               Hoch              UPS-Revision, Zelltopologie, zulässige Zellen, Schutz und Power-Path prüfen   Offen

  O02               Hoch              IR-Bestrahlung und Thermik fachgerecht bewerten                               Offen

  O03               Hoch              arm64/Trixie, H264Encoder und I²S-Overlay testen                             Teilweise

  O04               Hoch              Stromverbrauch Tag/Nacht und Ladebetrieb messen                               Offen

  O05               Hoch              Pairing, TLS-Bindung, signiertes SDP und Replay-Schutz spezifizieren          Offen

  O06               Hoch              Relay-Rendezvous bei blockiertem mDNS und beidseitiger Isolation definieren   Offen

  O07               Hoch              Kamera-/Audiofehler, Heartbeat und Alarmierung implementieren                 Teilweise

  O08               Mittel            Akku-Fuel-Gauge, Messrichtung, Kalibrierung und Abschaltung prüfen            Offen

  O09               Mittel            Gehäuse, Antennenfreiraum und Zugentlastung entwerfen                         Offen

  O10               Mittel            Elternclient-Hardware und Mehrstream-Kapazität bestimmen                      Offen

  O11               Mittel            IPC- und Wire-Schemas, Rollen, Konfigurationsvalidierung festlegen            Teilweise

  O12               Mittel            Serverbetrieb, Kosten, Zugangsdaten und App-Hintergrundbetrieb klären         Offen

  O13               Mittel            Repository, Installationsskript, systemd-Units und CI anlegen                 Teilweise

  O15               Hoch              USV-Direktmontage mechanisch prüfen (T20), vor Inbetriebnahme                 Offen

  O14               Mittel            Wiederanlauf nach Shutdown, Tasterkonflikte und Werksreset testen             Offen
  -----------------------------------------------------------------------------------------------------------------------------------

Nächster Schritt: O15, O01 und O03; keine endgültige Beschaffung der Akku-/IR-Komponenten vor Kompatibilitätsprüfung.

## Android-Aufgaben (O21 teilweise umgesetzt, übrige offen)
O13: Grundinstallationsskript vorhanden; Zielhardware-Installation wiederholt erfolgreich (Konfigurationsvergleich/Negativtest offen); Dienstimplementierung und systemd-Units offen.

O03/O07: Kamera-/Encoder-Kurztests bestanden, adaptive Motion-Grundfunktion getestet; lokaler Monitoring-Kurztest der neuen Laufzeitmodule bestanden; bisherige Laborwerte siehe CHILD_LAB_RESULTS_2026-12-01.md, Schnittstellen siehe CHILD_CAMERA_MODULES.md.

| ID | Priorität | Aufgabe |
|---|---|---|
| O16 | Hoch | SDK/AAR/ABI/Lizenz und H.264/Opus-Interop-Spike (T27/T35) |
| O17 | Hoch | FGS, Doze, OEM, Alarmkanäle und Gerätematrix validieren (T37/T38/T23/T30) |
| O18 | Hoch | DIRECT-AP-Rolle, Provisionierung, WLAN/ICE-Routing und Rechte prüfen (T24/T25/T35) |
| O19 | Hoch | Android-Identität, TLS, Backup/Widerruf mit O05 spezifizieren (T26/T31) |
| O20 | Hoch | Mehrkamera-Zustände, Audioauswahl, Sensorfehler und ACK/Lease mit O07/O11 spezifizieren (T28/T34) |
| O21 | Mittel | Android-Grundgerüst, lokale Simulation, CI und Messprofil teilweise umgesetzt; CI und erster manueller Laborlauf erfolgreich; externer Simulator und vollständige Geräteprüfung offen (T29/T32/T33) |
| O22 | Hoch | Teilweise erledigt: Schlüssel/Secrets laut Nutzer eingerichtet; erster GitHub-Prerelease veröffentlicht und installiert; unabhängige Prüfsummen-/Updateprüfung offen (D16/T36) |

## Alpha-2-Netzwerk (D19, vorgeschlagen)

O05/O11/O19/O20: gemeinsamer Labor-Wire- und TLS-Entwurf dokumentiert; Review, Zertifikatsprovisionierung und Implementierung offen. Produkt-Pairing/Signaling bleiben offen. O18: WLAN-Routing/Discovery und Berechtigungen im Labor prüfen. O21: externer Python-Simulator im separaten Entwicklungschat, Android-Transport danach/parallel; T39–T44 offen. Keine neuen Aufgaben-IDs erforderlich.

Simulator Alpha 2: erster Implementierungsentwurf auf Aufgabenbranch; O21 teilweise umgesetzt. T39–T44, Empfängerprüfung von request_id-Eindeutigkeit und Ressourcenmessung offen. Produktaufgaben unverändert.

Android Alpha 2 Abschnitt 1: O20/O21 teilweise umgesetzt (Codec, Transportabstraktion, Sitzungsüberwachung und lokale Simulation). O19 (Zertifikatsimport/TLS), O18 (WLAN/mDNS), realer WSS-Adapter, Export/konfigurierbare UI-Verzögerung und Interop offen; keine Abnahme.

Alpha 2 Abschnitt 2: O19 teilweise implementiert (Labor-PKI-Import, AndroidKeyStore-Container, TLS-Kontext und Verwaltungsoberfläche). T39/T44 Geräte-/Interop-Teilnachweise offen; produktive Identität/QR-Pairing O05 weiterhin offen. Nächster Schritt WSS/WLAN-Adapter (O18/O20/O21) mit verpflichtender Prüfung vor Upgrade.

Alpha 2 Abschnitt 3: O18/O20/O21 teilweise implementiert (WSS, lokale manuelle IPv4, WLAN-Bindung, Status und FGS). Discovery/IPv6/Netzauswahl/Diagnoseexport in Abschnitt 4, Gerätetest/Paketmitschnitt/Interop-Nachweis T39–T44 offen. Keine Servercode- oder Wire-Änderung.

Externer Relay: O06/O12 teilweise implementiert (WSS-Rendezvous, coturn, Docker/GHCR-Workflow). Produkt-Wire und Clientadapter O05/O11, TURN-Integration, Härtung, Lastmessung und Veröffentlichung offen; siehe [Relay](../server/README.md).

Externer Relay: automatisierte TURN-Protokollintegration als Teilnachweis zu O06/O12 ergänzt. Reale Netz- und WebRTC-Integration, Host-Härtung, Ressourcenmessung und Veröffentlichung weiterhin offen. [Testmatrix](../server/tests/README.md).

O12 (hoch vor Internetfreigabe): coturn-Paketversion auf Sicherheitsupdates prüfen/wechseln (Debian Security Tracker, siehe SECURITY.md), Regressionstests einschließlich IPv4-/IPv6-ACL und Wiederverbindung wiederholen. Aufräumfristen fehlgeschlagener Allokationen und Wiederverwendung von 5-Tupeln separat messen.

O12: Aktualisierung auf coturn 4.19.2 aus festem Upstream-Commit implementiert. Regression in Relay CI, SBOM/CVE-Prüfung und Ressourcenmessung offen. Der alte Paketversionsblocker ist adressiert, keine Produktfreigabe. [Builddetails](../server/turn/README.md).

O12: automatisierte Relay-Ressourcenmessung implementiert (GitHub Actions und Linux-Docker-Host). CI-Ergebnisse und Zielserver-Wiederholungen auswerten, coturn-Quoten anhand des Zielprofils bewerten, Ressourcenlimits erst nach Messung ändern. [Benchmark](../server/benchmarks/README.md).

O12: erste CI-Benchmark-Messreferenz erfolgreich ([Ergebnisse](RELAY_BENCHMARK.md)); acht Single- oder vier Dual-Streams für kurze synthetische Last nachgewiesen. Weitere Dual-Allokationen abgewiesen. Quotenentscheidung, Wiederholung auf Zielhardware, Dauerlauf und Sicherheitsprüfung offen.

Alpha 2 Abschnitt 4/5: Discovery/UI/AlarmSettings/Diagnoseexport im Aufgabenbranch, zusätzliche Mehrserver- und Routenwechsel-Interop. O17–O21 teilweise umgesetzt; 30-min-/8-h-Gerätetest, HB/ACK-Aussetzeranalyse, Paketmitschnitt und Android-Keystore/TLS-/NSD-Abnahme offen. Keine Produkt-Pairing-/Media-Freigabe. T36 Release/Update und T39–T44 offen. [Geräteablauf](ANDROID_LAB_CHECKOUT.md).

O07/O11/O13: Lokaler Medienprozess mit YAML-Validierung, MediaHealth und Analyseworker implementiert. 22 gezielte Softwaretests laut bisherigem Testprotokoll bestanden; lokaler Monitoring-Hardware-Kurztest 03.12.2026 bestanden. Nächster Schritt: ereignisgesteuerte Encodersteuerung im expliziten lokalen Labormodus und Prüfung des neuen Workers während Encoderwechseln. Encodersteuerung, IPC, Watchdog und produktiver Dienst fehlen. Siehe CHILD_MEDIA_RUNTIME.md.

O07/O11/O13: Ereignislogik und lokaler Encodercontroller mit Fortschrittsprüfung implementiert; 27 gezielte Softwaretests bestanden. Lokale Hardwaretests --lab-events am 03.12.2026 bestanden (Ruhe, Nachlaufverlängerung, zweiter Encoderzyklus, kontinuierliche Analyse). Nächster Softwareschritt: IPC und Zustandsabgleich; CI-Formatprüfung und vollständige Testsuite in Lauf 47033027527 unter Python 3.11/3.13 bestanden; kein Merge. IPC, Audio, manuelle Lease, autorisierte Empfänger und externer Watchdog offen. Siehe CHILD_EVENT_ENCODING.md.

O07/O11/O13: IPC-Labormodi Core/Media, Socket-Server/Client, Statusabgleich, 3-s-Laborfreigabe und Core-Ereignisentscheidung implementiert. CI 81/81 je Python 3.11/3.13 erfolgreich. Zwei-Prozess-Hardware-Kurztest 03.12.2026 in beobachteten Funktionen bestanden (2 IPC-Verluste, OFF, Reconnect, Restnachlauf, Analyse). Signalzeitpunkte/Exitcodes fehlen; Medienverlust bei laufendem Core, Bewegung ohne Core, erneuter Core-Start nach Ende, HOLD-Verlängerung im IPC-Modus und Ressourcenmessung offen. Nächste Entwicklungsphase Audio/INMP441; restliche IPC-Teilprüfungen vor Freigabe. Getrennte Dienstkonten, Watchdog, Audio, Netzfreigabe und vollständige Protokollfunktionen offen. Siehe CHILD_IPC.md.

O03/O07: Audio-Laborstufe 1 implementiert. ALSA-Overlay, S32_LE-Format, kleine Puffer und 60-s-Aufnahme erfolgreich; VOX -35 dBFS ohne Aktivierung. Kalibrierlauf -60 dBFS mit 19 Aktivierungen, Hintergrunddrift beobachtet. V2-Hardware-Kurztest bestanden: 982 aktive Blöcke, stabile Schwelle -60 dBFS nach Einschwingen; längerer Sprach-/Ruhetest offen. Nächste Entwicklungsphase kombinierte Medienüberwachung, IPC-Geräuschstatus und Opus. Elektrische/PCM-Bitprüfung und Ausfalltests offen. Keine Freigabe. Siehe CHILD_AUDIO.md.

O03/O07/O11: gemeinsame AV-Labormodi mit AudioWorker, Mediengesundheit, IPC v2 und Bewegung ODER Geräusch implementiert. Zwei-Prozess-Hardware-Kurztest in beobachteten Funktionen und gezielter ALSA-Prozessausfalltest bestanden (Core UNKNOWN nach ca. 100 ms, Encoder OFF nach ca. 487 ms). Nächster Entwicklungsschritt GStreamer/Opus-Laborintegration. Motion-only-Start aus OFF im AV-Modus, weitere Audiofehlerfälle, Core-Ausfall im AV-Modus und Ressourcenmessung offen. Doppelten Cleanup-Traceback bei Medienfehler vereinfachen. Ressourcen, Audio-/Kamera-Synchronisierung und Netzbetrieb offen. Siehe CHILD_AV.md.

**Prioritätsänderung 04.12.2026 – R20/O07/O11:** Vor Opus/WebRTC zunächst getrennte Fehlerdomänen, unabhängige Medienlebenszyklen, DEGRADED, getrennte Freigaben und IPC-v3-Konzept implementieren/testen. Gesunder Medienpfad bleibt bei isoliertem Fehler erhalten; kontinuierlicher Rückfall vorgeschlagen. Audio-only-Encoding nach Opus, Alarmierung am Elternclient/App später prüfen. Vorherige AV-Tests bleiben historische Teilnachweise, neue Fehlerstrategie noch nicht getestet. Siehe CHILD_MEDIA_RESILIENCE.md.

R20/O07 Stufe 1: getrennte lokale Audio-/Video-Fehlerdomänen und DEGRADED-Labormodus implementiert. CI 47326439216 erfolgreich (130 Tests je Python 3.11/3.13). Hardwaretests A–D der lokalen Stufe 1 bestanden (B/D nach Kalibrierempfehlung -55 wiederholt). Nächster Schritt IPC v3, feinere Fehlerklassifikation und unabhängige Recovery; Opus anschließend. Alte v2-Freigabe unverändert. Keine Freigabe.

VOX: -55-dBFS-Kurztest unterdrückt ruhiges Atmen und simuliertes Bettdeckenrascheln, normale Sprache erkannt, leise Sprache nicht. B/D nach Empfehlung -55 erfolgreich wiederholt; spätere Kalibrierung -57 und ggf. zusätzliche Merkmale/Diagnostik, Einstellbarkeit am Elternclient vorsehen. Keine pauschale Anhebung auf -50 oder endgültige Schwellenentscheidung.

Integrationsmeilenstein: A–D mit dokumentiertem lokalen Testumfang bestanden, -55 dBFS für B/D vom Nutzer bestätigt (vorläufige VOX-Einstellung). Nach erfolgreicher gemeinsamer CI und Freigabe des Integrations-PR folgt IPC v3. Keine Betriebsfreigabe.

R20/O07/O11 Stufe 2: IPC v3 mit getrennten Freigaben und Video-OFF-Abgleich implementiert (PR #28), CI 47337072221 bestanden (165/165 je Python-Version). Nächster Schritt kombinierter Zwei-Prozess-Hardwaretest inkl. Lease-Verlust/Recovery der IPC-Verbindung bei Teilausfall. Feinere Fehlerklassifikation, tatsächliche Medien-Recovery, Opus und Elternclientalarm offen. Siehe CHILD_IPC_V3.md.

IPC v3 Hardware: Test 1 in beobachteten Funktionen bestanden; Test 2 unerwarteter ALSA-Overrun in Startphase, Audio-Startfehler und Totalausfall korrekt behandelt. Nächster Schritt unveränderte Wiederholung Test 2 bei beiden MONITORING, bei wiederholtem Xrun Startlast/Puffer untersuchen; keine stillschweigende Xrun-Unterdrückung. Signalzeitpunkte Test 1 nachreichen falls vorhanden. Recovery/Opus/Netz/Elternclientalarm offen. CHILD_IPC_V3.md.

IPC-v3-Wiederholung Test 2: Audioanalyse und logische Freigabe bei isoliertem Videoausfall aus OFF bestanden, kein erneuter Xrun. Kurzer Ergänzungstest bei ACTIVE vor Video-Fehlerinjektion und Geräuschaktivierung danach empfohlen; anschließend unabhängige Medien-Recovery. Startlast-/Xrun-Risiko, Einzel-Clipping beim Start, weitere Test-3-Fälle und exakte Signalzeiten offen. Keine Puffer- oder Codeänderung.

IPC v3: Ergänzungstest ACTIVE/Videoausfall und neue Sound-Aktivierungen danach bestanden. Lokale Kernprüfung abgeschlossen, weitere Test-3-Fälle, exakte Signalzeiten, Ressourcen und Xrun-Ursache offen. Nächste Entwicklungsphase unabhängige Medien-Recovery mit Generationen, begrenztem Backoff und erneuter Validierung; gesunden Pfad/IPC erhalten. Kein Code-/Pufferwechsel, keine Produktfreigabe.

R20/O07/O11 Stufe 3: unabhängige Recovery und IPC v4 implementiert (PR #29 auf #28). CI 47345077195 bestanden (191/191 je Python-Version). Nächster Schritt Hardwaretests A/B; weitere reale Fehler/Startup-Xrun, blockierte Cleanup-Fälle, Ressourcen, feinere Fehlerisolation, Opus und Netz/Elternclientalarm offen. Kein Merge/Deployment; CHILD_RECOVERY.md.

R20-Stufe 3 Hardware: A bestanden inklusive echtem Start-Xrun und zweiter Backoff-Stufe, B aus OFF bestanden. Ergänzung B aus ACTIVE und Ereignisse während/nach Recovery; danach wiederkehrenden Startup-Xrun diagnostizieren, Max-Gap/PTS/Clipping je Generation protokollieren. Budgetreset/Erschöpfung, Cleanup-Blockade, IPC-Ausfall während Recovery, Ressourcen und Langzeit auf Hardware offen. PR #29 in IPC-v3-Branch gemergt, Integration nach main noch erforderlich. Kein Merge/Deployment.

O12: GHCR-Workflow mit nativem AMD64-Test und Übernahme des exakt getesteten Images ergänzt; erster Upload nur nach expliziter Freigabe. Vollständige CVE-/SBOM-Prüfung und öffentliche Betriebsfreigabe bleiben offen.

O12: ARM64-Serverimage und ARM64-Laufzeittests entfallen auf Nutzerwunsch (05.12.2026); Kinderclient D11 unverändert.

R20-Stufe 3, 05.12.2026: Ergänzung B aus ACTIVE bestanden; PR #30 nach main gemergt. Nächster Schritt Startup-Xrun-Diagnose und zusätzliche Max-Gap-/PTS-/Clipping-Telemetrie je Generation, danach getrennte Startreihenfolge-/Puffervergleichstests. Weitere Recovery-Randfälle und Langzeit-/Ressourcen-/Netzvalidierung offen. Kein Code-/Pufferwechsel.

R20/O03/O07/O11: Diagnose und reproduzierbarer Startlast-/Puffervergleich implementiert in PR #33. D0–D8 siehe CHILD_MEDIA_DIAGNOSTICS.md. Zuerst 5 parallele Starts bei 80 ms, dann getrennte Varianten und Messauswertung; keine voreilige Standardänderung. Weitere Recovery-Randfälle, Ressourcen/Dauerlauf, feinere Fehlerisolation, VOX-Optimierung, Opus/Netz/Elternclientalarm offen.

Diagnose D0/D2a: ALSA-Puffergrößen bestätigt, erneuter Xrun in 1/5 parallelen 80-ms-Starts, keine akute Speicher-/Temperaturknappheit in Messstichproben. Nächste Schritte D1 und D2b/c, D3a/b, Rohlogs des Fehlerlaufs und results.csv prüfen. Standards unverändert.

D1–D3 Screening abgeschlossen. D4: je 20 weitere Starts parallel 80 und video-first 80 ms; Startreihenfolge statt größerem Puffer bevorzugt prüfen, Gesamtstartzeit und Videoabstände beachten. Kamera-Startlast als Hypothese gestützt, konkrete Ursache offen. Keine Standardänderung. D5–D8 folgen.

D4 abgeschlossen: video-first 80 ms als Kandidat bestätigt, beide Varianten 20/20 fehlerfrei, deutlich geringere Audioempfangsabstände bei Staffelung. Nächster Schritt zustandsabhängige Startkoordination mit begrenzter Wartezeit und Audio-Start bei Videofehler, separat validieren; anschließend D5–D8. Kein Standardwechsel ohne Freigabe.

D4a/D4c/D4b.2 Hardware-Kurztests bestanden, D4b (1 s) teilweise bestanden wegen eines Xruns mit erfolgreicher Recovery. D4.3: dynamischer Start als Standard im IPC-v4-Recovery-Modus implementiert; Software-CI und kurzer Hardwaretest ohne Diagnose offen. D5 kontrollierte Ereignissteuerung/Encoderlast/VOX danach, D6–D8, Produktfreigabe und Xrun-Ursache offen. Keine Änderung der Health-/Puffergrenzen. CHILD_MEDIA_DIAGNOSTICS.md.

D4.3 Software-CI 47560755541 für Commit 9eac47d bestanden: je 229/229 Tests unter Python 3.11 (18,97 s) und 3.13 (18,62 s), Ruff-Lint und Formatprüfung erfolgreich (67 Dateien). Vier zusätzliche Testfälle gegenüber 225, einschließlich Default-Timeout-Validierung und Recovery-Integration ohne Diagnose. Zielhardware-Regression des neuen Defaults bleibt offen. Kein Merge/Release/Deployment oder Produktfreigabe.

D4.3 Hardware-Regression am 05.12.2026 bestanden: fünf reguläre Recovery-Starts mit implizitem dynamischem Standard ohne Diagnose, 5/5 motion_healthy, Media MONITORING Median 5,188 s, Core 5,272 s, beide Generationen 1, kein Xrun/Recovery, IPC epoch 1 bis regulärem Testende, Cleanup laut Skript bestätigt, 10/10 Throttling 0x0. Keine periodischen Metriken; Encoder durchgehend OFF. D4b-Stressbefund bleibt offen; Startdiagnose im vorgesehenen Umfang abgeschlossen, D5 folgt. Keine Produktfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D5 (06.12.2026): 6 Teiltests bei -55 dBFS/50 cm, alle Media Exit 0, kein Xrun/Recovery, vollständiges Cleanup, 10556 H.264-Frames; D5a bestanden, D5g technische Dauerlast bestanden (24,998 fps), Ereignistrennung D5b/c/d/e teilweise bzw. nicht eindeutig (vorzeitiger HOLD und zusätzliche Motion). Gezielte Wiederholung nach IDLE/OFF und kontrollierter Umgebung empfohlen. Nutzerentscheidung: -55 dBFS beibehalten, keine -57-Vergleichskalibrierung; D5f nicht ausgeführt, Empfindlichkeits-/Fehlalarmnachweis offen und spätere Anpassung bei Bedarf. Keine Code-/Konfigurationsänderung, keine Betriebsfreigabe. CHILD_MEDIA_DIAGNOSTICS.md.


Nutzerentscheidung 06.12.2026 – D5 vorläufig beendet: Die beobachtete technische Encoderstabilität genügt für die Fortsetzung der Entwicklung. Keine Wiederholung D5b/c/d/e (D5.2) oder D5f in dieser Phase. Bestehende Motion-Parameter und lokal konfigurierte VOX-Schwelle -55 dBFS unverändert; Anpassung der Auslöseempfindlichkeit bei Bedarf anhand späterer praktischer Erfahrungen nach sicherer Produktvalidierung. D5a und technische D5g-Lastprüfung bestanden; übrige Ereignisprüfungen behalten ihren tatsächlich erreichten Teilstatus, Empfindlichkeits-/Fehlalarmnachweis zurückgestellt, nicht bestanden erklärt. R09/R10/R20 unverändert, keine vollständige Abnahme oder Einsatzfreigabe. Nächster Entwicklungsschritt D6 (IPC-/Recovery-Randfälle), danach D7/D8. Nur Dokumentation; keine Code-/Konfigurationsänderung, kein Merge/Deployment.

D6-Erstversuch 06.12.2026: D6a vor Fehlerinjektion wegen arecord-Identitätsprüfung im externen Testskript abgebrochen, kein Xrun/Recovery, beide Worker sauber beendet, Konfiguration unverändert. Runner r2 mit Dateiidentitätsvergleich und detaillierten Identitätsmarkern statt starrem exe-Zielnamen, lokale Selbsttests bestanden; Zielhardware-Wiederholung D6a offen, D6b–f nicht begonnen. Keine Änderung der Medienimplementierung. CHILD_MEDIA_DIAGNOSTICS.md.

D6a Wiederholung mit Runner r2 am 06.12.2026 bestanden (12/12 Prüfungen): tatsächliches ALSA-Binary aplay, acht Identitätschecks erfolgreich, SIGTERM an eigenen arecord-Prozess aus bestätigtem IDLE/OFF. Video-Rückfall ACTIVE +413 ms, Audio gen 2 HEALTHY +3,130 s ab Signal, Backoff 1,027 s, Video gen 1/IPC epoch 1 erhalten. Regulärer 30-s-Recovery-Hold, Encoder OFF 496 ms nach Core IDLE, 822 Frames in einem Zyklus, keine weiteren Fehler/Xruns, vollständiges Cleanup. Media/Core Exit 1 erwartet; Skript Exit 0, Throttling 0x0, Konfiguration unverändert. D6b–f und weitere D6g-Prüfung offen. Keine vollständige R20-Abnahme, keine Codeänderung oder Betriebsfreigabe. CHILD_MEDIA_DIAGNOSTICS.md.

D6b–f Hardwareprüfung 06.12.2026 bestanden: 7/7 Teiltests, 99/99 Prüfungen, mit D6a 111/111. Totalausfall mit IPC epoch 1 erhalten; Budgetreset nach 60,012 s, Backoffs 1,040/2,013/4,042/8,011/16,039 s, EXHAUSTED gen 6 mit weiterlaufendem Video. Core-Pause 8 s, beide Freigaben widerrufen, gesunde Kamera bleibt OFF bis Reconnect epoch 2. Verspäteter Core, Media-Neustart am selben Socket bei laufendem Core und IPC-v3-Ablehnung erfolgreich. Kein unerwarteter Xrun/Fehler, 28/28 finale/Restart-Cleanup-Nachweise, 14/14 Throttling 0x0. D6a–f im definierten Umfang abgeschlossen, D6g gezielte Softwareprüfung noch offen, danach D7. Keine vollständige Produktabnahme; nur Dokumentation. Details CHILD_MEDIA_DIAGNOSTICS.md.

D6g 06.12.2026 bestanden: zehn zusätzliche Softwarefälle für permanente Initialisierungsfehler, EXHAUSTED/BLOCKED, Cleanup-Barriere, alte IPC-Epoch und veraltete Einzel-/Gesamtstatus. CI 47663706659 (eb647e0) je 239/239 Python 3.11/3.13, Ruff und 67 Dateien bestanden. Vorherigen Testaufbaufehler durch zu große Fake-Clock-Zeitverschiebung korrigiert; keine Laufzeitcode-/Konfigurationsänderung. D6 im definierten lokalen Laborumfang abgeschlossen, D7 (30 min/2 h) folgt. Keine vollständige Produktfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D7b 06.12.2026: 2-h-Medienlauf unter natürlicher Haushaltslast vollständig durch Rohlogs belegt, 40 Encoderzyklen/159748 Frames, ca. 88 % Encoderlast im nominalen Messfenster, 25,000 fps, Analyse 10/50 Hz, keine ungeplante Recovery/Xruns, gen 1/epoch 1, finales Worker-Cleanup bestätigt. Media-RSS +272 KiB (5-min-Mediane), Swap 0, Tmax 54,23 °C. Ein Clipping-Sample; Runner-Abschluss fehlt, nur initiales Throttling 0x0, keine weiteren Marker/Exitcodes/End-Konfigurationsprüfung. Ursache des Runner-Abbruchs offen; formaler D7-Abschluss nicht bestätigt, D7a nicht separat ausgeführt. Nachträgliche Rohlog-Auswertung, Systemlogs/Throttling prüfen, keine 2-h-Wiederholung allein wegen unregelmäßiger Reize empfohlen. Keine Laufzeitcodeänderung oder Betriebsfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D7-Nachtrag 06.12.2026: Nutzer schloss SSH kurz nach Start; Runner-Verlust plausibel, kein OOM-Kill laut Nutzer. Boot 16:08:22 vor Test, nachgereicht get_throttled=0x0 im selben Boot. Technische Dauerlaufprüfung abgeschlossen, formaler Runner-Nachweis weiterhin unvollständig (Exitcodes/Endhash/Marker fehlen; Clipping 1, D7a nicht separat). D8 folgt separat; keine Betriebsfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D8a (06.12.2026): separater Branch feature/child-media-components auf PR-33-Basis 2c9dd88. Entwurf für getrennte Quellen-/Analyse-/Encoderzustände, selektive Recovery und explizit versionierte Freigaben; IPC v4 bleibt unverändert. CHILD_MEDIA_D8.md enthält Arbeitspakete D8a–e. scripts/check_d8.sh prüft GStreamer-/PyGObject-Verfügbarkeit und synthetischen Opus-Rundlauf ausschließlich lokal; Zielhardwaretest offen. Kein Runtime-Umbau, keine neue verbindliche Entscheidung, keine Betriebsfreigabe.

D8a Zielhardware 06.12.2026 bestanden: GStreamer 1.26.2, sieben Plugins vorhanden, synthetischer 2-s-Opus-Rundlauf mit EOS/NULL in 0,22749 s gst-launch-Ausführungszeit (nicht Codec-Latenz). PR #33 gemergt, D8-Branch mit main abgeglichen, PR #34 Entwurf. D8b.1 isolierte Komponentenmonitore/PCM-Queues implementiert, 18 neue Tests; CI 47691912893 je 257/257 Python 3.11/3.13, Ruff/70 Dateien bestanden. Noch keine Laufzeitintegration oder selektive Recovery, keine IPC-/Konfigurationsänderung, kein Deployment. D8b.2 folgt, siehe CHILD_MEDIA_D8.md.

D8b.2 (06.12.2026): eigenständiger AudioSourceWorker/VoxWorker mit begrenzter PCM-Übergabe, unabhängigen RecoveryPath-Budgets und Quell-/VOX-Generationsabgleich. 11 zusätzliche Tests mit simulierten Quellen und echten Threads. Bestehende IPC-v4-Laufzeit und Konfiguration unverändert; noch keine CLI-/Hardwareintegration oder Opus-Ausgabe. CI-Nachweis im PR #34, Details CHILD_MEDIA_D8.md. Keine Betriebsfreigabe.

D8b.3 (06.12.2026): eigenständiger VideoComponents-Laborbaustein, dauerhafter Kamera-Callback, separater Motion-Worker mit 2-Frame-Queue, selektive Motion-/Encoder-Recovery, explizites Encoder-OFF, Quellgeneration und kurze lokale Laborfreigabe. Gemeinsame native Hardwaredomäne bei unbestätigtem Cleanup gesperrt. Neun neue Softwaretests; CI-Nachweis im PR #34. Noch keine CLI-/IPC-/Hardwareintegration, keine Netzfreigabe. Details CHILD_MEDIA_D8.md; D8c folgt.

D8c.1 (06.12.2026): IPC-v5-Schema mit sechs Komponenten, Statushistorie, epoch-/quell-/encodergebundener einmaliger Freigabe und expliziter OFF-Quittierung; Core-Entscheidung mit Analyse-/Encoder-/Quell-Fallback und Nachlauf. Vorhandener Unix-Socket-Server um expliziten v5-Dispatch erweitert, v1–v4 unverändert. CHILD_IPC_V5.md beschreibt Vertrag und notwendige D8c.2-Laufzeitadapter. Simulierte Status-/Socket-Tests; CI-Nachweis im PR #34. Keine CLI-/Hardwareintegration, Opus oder Netzfreigabe. D8c.2 offen.

D8c.2 (06.12.2026): gemeinsame v5-Laborlaufzeit mit dynamischem Start, echten Fortschrittszeitpunkten, reservierten H.264-Token, expliziter Core-/Media-CLI --lab-ipc-v5, Reconnect/Lease und Cleanup. Zehn Integrationstests; CI-Nachweis im PR #34. Opus UNAVAILABLE, DEGRADED/FALLBACK und Core Exit 1 erwartet; H.264 nur lokal verworfen. Zielhardwareprüfung offen; D8d folgt nach Smoke-Test. Keine Änderung von IPC-v4-Modus, Konfiguration oder Produktfreigabe. Details CHILD_IPC_V5.md.

Android Abschnitte 4/5 (06.12.2026): PR #24 gemergt, CI am Revert-Stand erfolgreich. Härtung Discovery/Diagnose und 0.1.0-alpha.2 / VersionCode 2 als Labor-Prerelease vorbereitet; T36 Obtainium optional, keine automatische Installation während Überwachung. O17–O22 Geräteprüfung und Release offen; T39–T44 weiterhin keine Abnahme.

## R21 – Mehr-Empfänger-Betrieb (07.12.2026, offen)

O03/O04/O07/O10/O11/O05/O06/O12/O20: Zwei unabhängige autorisierte Elternsitzungen, gemeinsamer Encoder (Machbarkeit), getrennte Warteschlangen, Heartbeat, Live-Leases, Peer-Widerruf, Konfigurationskonflikte, DIRECT-/Relay-Topologie und Ressourcenbudget spezifizieren. Ein- und Zwei-Empfänger-Betrieb auf Zielhardware vergleichen; Abnahme gemäß R21-Teilprüfungen in TESTPLAN.md. Bestehende Ein-Empfänger-Laborimplementierung nicht als R21-konform werten. Keine neue Aufgaben-ID.

## R22/R23 – offene Arbeiten (07.12.2026; beschlossen)

O05/O11: Konfigurationsschema, Rollen, Revisionskonflikte, persistente Transaktionen/Media-Übernahme, authentifiziertes BLE-Bootstrap; O14: eindeutige Taster-/LED-Logik; O03/O04/O18/O19/O20: BlueZ/Android/Linux-Interop, parallele WLAN-/BLE-Last und Rechte. Konkrete Sicherheits-/Wire-Spezifikation vor Implementierung; Machbarkeit und Hardwaretests offen. Kein Internet als Voraussetzung für lokalen Betrieb; Profil-Rollback und sichtbare Verbindungsfehler.

### Zurückgestellt – R24

O06/O12/O18: Portal-Erkennung und -Anmeldung, Isolation/Ablauf und Browser-/Proxy-Ressourcenprüfung ausschließlich nach erneuter Nutzerfreigabe. Kein Blocker für R22/R23 oder aktuelle Meilensteine. Bestehende DIRECT-/Relay-Aufgaben bleiben aktiv. Keine neue Aufgaben-ID.

## Android-UI – offene Arbeiten (07.12.2026)

O17/O21: UI gemäß APP-R01–APP-R07 ausarbeiten, zunächst mit simulierten Zuständen; Ereignisprotokoll und Persistenz spezifizieren. O12/O17/O21: APP-R08 mit echten Android-Geräten prüfen (Sperrbildschirm, Bildalter, Datenschutz, Energiebedarf, Text-Fallback). O05/O11/O18/O19/O20: R22/R23 in Kopplung und gerätespezifische Einstellungen integrieren, keine ROI-Oberfläche im MVP. APP-R09 ist eine spätere Erweiterung; vor Implementierung Ereignis-/Medienzuordnung, Speicherort, Schutz, Löschung und Ressourcenbudget spezifizieren. Keine neue globale Aufgaben-ID, kein aktueller Aufnahmeumfang. Siehe [APP_REQUIREMENTS.md](APP_REQUIREMENTS.md) und [ANDROID_TESTPLAN.md](ANDROID_TESTPLAN.md).

D8c.2 Zielhardware-Smoke-Test 07.12.2026 bestanden: Runner D8c2-r1, 90 s, zwei IPC-Epochen mit zwei H.264-Zyklen (~25 fps in Stichproben), reservierte Token [1,1]→[1,2]→[1,3], keine Quellen-/Analyse-Recovery, Timeout-Start 4065,651 ms, alle vier Aufnahme-/Analysekomponenten gesund nach 6,244 s, Opus erwartungsgemäß UNAVAILABLE. Media/Runner Exit 0, Core zweimal Exit 1 erwartungsgemäß, Cleanup bestätigt, Throttling vor/nach 0x0, Konfiguration unverändert. Keine vollständigen Last-/Latenzstatistiken, gezielte Fehler-/Lease-Prüfung und Gesamtabnahme offen. D8d folgt; Details CHILD_IPC_V5.md. Keine Codeänderung oder Betriebsfreigabe.

D8d (07.12.2026): lokale GStreamer-Opus-Kodierung im IPC-v5-Labor, eigene PCM-Queue und Encoder-/Recovery-Token, separate Codec-Worker, keine Medienaufzeichnung/Netzausgabe. Initialer Warmup ohne künstlichen Recovery-Hold. Softwaretests mit Codec-Double; CI-Nachweis im PR #34. Native Python-GStreamer-/Zielhardwareprüfung und D8e offen. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d Hardwareversuch 07.12.2026: synthetischer Python-GStreamer-Test mit 1.26.2 an StructureWrapper.get_name() abgebrochen, D8d.2 nicht gestartet; Runner Exit 1, Konfiguration unverändert, Throttling 0x0 vor/nach. Korrektur mittels fester Gst.Caps und is_subset(Mono-Opus), sieben direkte pull()-Regressionstests. Nativer Wiederholungstest erforderlich, CI-Nachweis im PR #34. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d-Wiederholung 07.12.2026: D8d.1 bestanden (100/100 echte Opus-Pakete, 7914 Byte, Cleanup bestätigt, GStreamer 1.26.2). D8d.2 teilweise bestanden: beide Encoder auf Zielhardware aktiv, selektive H.264-Recovery nach encoder_pts_gap bei Erststart, Opus bleibt aktiv. Regulärer HOLD-Ablauf erzeugt kurz DEGRADED und unbeabsichtigten RECOVERY_HOLD/Neustart ohne protokolliertes neues Ereignis. Beide Core Exit 0, Media/Runner Exit 1; Cleanup/Throttling 0x0/Konfigurationshash bestätigt. Nacharbeit Startkoordination, Stopp-/Frischeauswertung und Diagnose vorgeschlagen; keine Grenzwertlockerung. D8d.2/D8e offen. Details CHILD_IPC_V5.md. Keine Codeänderung oder Produktfreigabe.

D8d.2-Nacharbeit (07.12.2026): Opus-vor-H.264-Core-Freigabestaffelung, expliziter STOPPING-Status, begrenzte IDLE-Stopptransaktion ohne künstlichen Recovery-Hold, echte Fortschrittszeitpunkte nach nativen Operationen, PTS-/Start-/Stoppdiagnosen. Sechs neue Regressionstests; CI-Nachweis im PR #34. Frische-/PTS-/Lease-Grenzen unverändert; echte Fehler weiterhin sichtbar, keine neue Freigabe ohne sichere OFF-Quittierung. Zielhardwarewiederholung offen; v5 Media/Core gemeinsam aktualisieren. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d-r2 (07.12.2026): nativer Opus-Test erneut bestanden; drei gestaffelte Starts ohne H.264-PTS-Fehler; zwei vollständige Nachläufe STOPPING→IDLE ohne unbeabsichtigten Neustart. Ein Opus-Pipelinefehler (RuntimeError) während erstem nativem H.264-Start (298,517 ms), selektive Recovery erfolgreich, Media/Runner Exit 1, Core zweimal Exit 0. Alle neun Modulhashes stimmen mit 96f3497 überein; Cleanup/Throttling/Konfiguration bestätigt. Stoppkoordination im Testumfang bestanden, D8d.2 wegen Opus-Fehler offen; spezifische Codecdiagnosen und wiederholte Erststarts vorgeschlagen, keine Grenzwertänderung. Details CHILD_IPC_V5.md. Keine Codeänderung/Produktfreigabe.

D8d.2 erweiterte Opus-Diagnostik (07.12.2026): spezifische Pipeline-/Bus-/Flow-Fehlercodes, PCM-/appsrc-Spitzenbelegung, optionaler appsink-Zähler, kompakte Zyklusmetadaten und Push/Pull-/Paket-Timing; keine Rohdaten. Appsink-Füllstand auf GStreamer 1.26.2 nicht verfügbar. Acht neue Softwaretestfälle; CI-Nachweis im PR #34. Parameter unverändert; gezielte frische Erststarttests offen. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d-diag-r1 (07.12.2026): fünf frische Media-Prozesse, vier fehlerfrei, alle fünf gemeinsame AV-Kodierung und Cleanup bestätigt. Lauf 1 component_startup_timeout vor erstem PCM (Opus-Nativstart 1598,256 ms), selektive Recovery 16,599 ms, Opus ACTIVE 2,620 s nach erstem Core-ACTIVE. Weitere Erststarts 509–595 ms, keine Queuefehler, PCM-Peak 1/4, appsrc 0–1/2, 3639 akzeptierte Opus-Pakete, mindestens 1815 H.264-Frames. Zehn Modulhashes stimmen mit 27b1ae8 überein; Runner Exit 1, Konfiguration/Throttling sauber. Ursprünglicher D8d-r2-Pipelinefehler nicht reproduziert. Vorinitialisierung ohne reale PCM und getrennte Startzeitmessung vorgeschlagen, keine Grenzwert-/Codeänderung. D8d.2/D8e offen. Details CHILD_IPC_V5.md.

D8d.2 (07.12.2026, Nutzerentscheidung): H.264 vor Opus bei gemeinsamem Start, danach einmalige GStreamer-Vorinitialisierung (GI/init_check/Plugin-Laden, keine Pipeline oder PCM). Video bei Vorbereitung/Fehler weiterhin verfügbar, keine neue Freigabe bei unbestätigter Vorbereitung. Separates Vorbereitungsbudget 5 s, alle bisherigen Encoder-/Frische-/Lease-/Puffergrenzen unverändert. Softwaretests und Hardwarevergleich, Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d-diag zweite Messreihe (07.12.2026): fünf frische Media-Prozesse 5/5 fehlerfrei, H.264 fünfmal vor Opus, Vorinitialisierung Mittel 491,835 ms, Opus-Nativstart Mittel 25,129 ms (−95,4 % gegenüber bisherigen erfolgreichen Erststarts). Core-Ereignis bis Media-ACTIVE Video/Audio im Mittel 345/637,2 ms; 3760 Opus-Pakete, mindestens 1917 H.264-Frames, keine Recovery/PTS-/Queuefehler. Alle Exits 0, Cleanup, Modulhashes 10/10 zu 9f1bb63, Konfig/Throttling sauber. H.264-Stopp 415,444 ms nach IPC-Trennung in Lauf 4 erneut beobachtet. D8d im bisherigen Testumfang abgeschlossen, D8e folgt (u. a. Kaltboot, vollständige Nachläufe, Fehler/Lease/Last). Ursprünglicher RuntimeError nicht reproduziert; keine vollständige Produktfreigabe. Details CHILD_IPC_V5.md. Nur Dokumentation.

D8e gestartet (07.12.2026): D8e.1 Kalt-/Neustart und früher Core mit natürlichem Vorbereitungsfenster, D8e.2 sechs vollständige Nachläufe in einer IPC-Epoch, neue Token und stabiles IDLE. Separater Runner test_D8e_1_2.sh r1, Syntax und Logparser lokal geprüft, Hardwarelauf offen. D8e.3 selektive Komponentenfehler, D8e.4 Lease/Reconnect, D8e.5 Ressourcen/Timing, D8e.6 Dauerlauf geplant. Referenz 9f1bb63 mit 361/361 Tests; keine Laufzeitcodeänderung. Details CHILD_MEDIA_D8.md. Keine Produktfreigabe.

D8e12-r1 Hardwareauswertung (07.12.2026): D8e.1 teilweise bestanden (Frühereignis und H.264 ACTIVE während Vorbereitung nachgewiesen, PTS-Lücke 240,033 ms bei Grenze 120 ms, selektive Recovery, Video-Fortschrittsunterbrechung 1,829 s; Media Exit 1). D8e.2 6/6 reguläre 30-s-Nachläufe und stabiles IDLE in gleicher Epoch, Motion/VOX abwechselnd nachgewiesen, keine Fehler, Media/Core Exit 0. Langer H.264-Stopp early 425/412 ms, reguläre Stopps cycles 27–38 ms. Beide Cleanup bestätigt, Hash/Throttling sauber, Runner Exit 1. Vorschlag Vorinitialisierung vor Aufnahme-Anlauf zur Vermeidung der Überlappung, keine Grenzwertlockerung; noch nicht umgesetzt. D8e.1 Nacharbeit, D8e.3–6 offen. Details CHILD_MEDIA_D8.md. Nur Dokumentation, keine Produktfreigabe.

D8e.3 (07.12.2026): Nutzer stellt Erststartoptimierung zurück; D8e.1 bleibt teilweise bestanden. Einmalige gezielte Health-Fehler für sechs Komponenten und Vorbereitungs-Exception im expliziten zeitbegrenzten v5-Labor implementiert. Zehn neue Softwaretestfälle, CI noch zu bestätigen. Separater Runner test_D8e_3.sh r1, Bash/Python-Syntax geprüft, Hardware offen. PTS-/Frische-/Lease-/Recovery- und Startparameter unverändert; Details CHILD_MEDIA_D8.md. Keine Produktfreigabe.

D8e.5 im lokalen Messumfang bestanden; D8e.6 zweistündiger natürlicher Haushaltsdauerlauf vorbereitet, Hardware und Auswertung offen. Keine externe Ereignisauslösung. T18 entfällt (Nutzerentscheidung 08.12.2026); übrige Zuverlässigkeitsprüfungen bleiben offen. Siehe CHILD_MEDIA_D8.md.

D9a isolierter Sensormodusvergleich vorbereitet (Hardware offen), D9b gestrichen, D9c feste Kamera-/Motion-Integration, D9d lange H.264-Stopps/Statusalterung, D9e Validierung offen. R01 geändert, kein Deployment. Siehe CHILD_CAMERA_D9.md.

D9a isolierter Vollsensor-Hardwaretest bestanden, D9c feste Geometrie und Luma/Motion/ROI integriert; CI und AV-/IPC-Hardwarevalidierung offen. D9b entfällt, D9d Stoppanalyse und D9e Regression offen. Bestehende config.yaml gezielt migrieren; keine automatische Migration.

09.12.2026: D9c integrierter Kurztest bestanden; D9d zurückgestellt (kein Fix), D9e gezielte Regression mit vorhandenem D9c-Runner (30 min vorgeschlagen), Hardware offen. O07/O17: Elternclient/App DEGRADED-Alarm erst nach ununterbrochen 1 s, Status sofort anzeigen und protokollieren, getrennte übrige Alarmregeln; Implementierung/Tests offen. Siehe REQUIREMENTS.md und CHILD_CAMERA_D9.md.

09.12.2026: D9e 30-min-Regression vollständig gelaufen, 16 vollständige AV-Zyklen plus Abschlusszyklus, keine Prozess-/Komponenten-Recovery oder Pufferfehler, fünf bekannte kurze DEGRADED/STOPPING-Abweichungen (Runner Exit 1). Strikt teilweise bestanden, gemäß D9d-Rückstellung ausreichend zur Prototypfortsetzung; lokale Entwicklung vorläufig abgeschlossen, WebRTC-Laboranbindung als nächster Schritt. Bildqualität/Empfindlichkeit, isolierte VOX-Regressionsabdeckung, Stopp-Ereignisrandfall, Alarmregel, Netz-/Sicherheits-/Langzeitabnahme offen. Siehe CHILD_CAMERA_D9.md. Keine Produktfreigabe.

09.12.2026 Android UI/A3a: APP-R01/02/05/06/07 im Labor umgesetzt, APP-R03/04 Einstiege ohne Produktbackend, APP-R08 Text statt Bild, APP-R09 zurückgestellt. Offen: UI-/Geräte-/Alarmregression, tatsächliche native H.264/Opus-Empfängerprüfung, authentifiziertes D10a-Signaling und native ICE-Routenbindung, Renderer/Medienfrische, R20-1-s-DEGRADED-Filter für frischen Produktstatus, R21/R22/R23. Keine Release-/Gerätefreigabe; [ANDROID_WEBRTC_LAB.md](ANDROID_WEBRTC_LAB.md).

## Lizenzierung – offen (10.12.2026)

O12/O16/O13: vollständiges paket-/artefaktbezogenes Fremdlizenzinventar (Pi, APK/AAR, Container, native/transitive Bibliotheken), notwendige Originalhinweise und korrespondierenden Quellcode inkl. ggf. Installation Information bereitstellen. AGPL-§13-Quellcodeangebot für modifizierten Netzwerkbetrieb, App-Lizenzseite, vollständige Release-Source-Bundles und H.264-Patentprüfung vor externer Freigabe. Lizenz-CI eingerichtet, Laufnachweis offen. Siehe LICENSING.md.

A3b: Smartphone/Pi-Labortest, native ICE-Routenprüfung und Paketmitschnitt, Negativtests, Hörbarkeit, Ressourcen, WSS-Regression offen. Ein-Empfänger-Syntheseprofil ist kein produktiver R21-Nachweis. A3c Renderer/Medienfrische/R20-Filter, A3d Pairing/Autorisierung und echte Medien weiterhin offen. [A3b](ANDROID_A3B_MEDIA_LAB.md).

T36/T39/T44 (10.12.2026): Alpha 5 veröffentlicht, vollständige Emulator-Update-Regression bestanden; Nutzer bestätigt Erhalt der Laboridentität nach Update (T36-Teilprüfung bestanden, T39/T44-Teilnachweis). Smartphone-Persistenz der Serveradressen/übrigen Einstellungen, Neustarts und erneute WSS-mTLS-Verbindung, ursprüngliche Verlustursache und vollständige Abnahme offen. Siehe ANDROID_TESTRESULTS.md. Keine Produktfreigabe.

10.–11.12.2026: Lokale Pi-WebRTC-Empfängeranalyse auf Nutzerwunsch eingestellt, Befund auf Pi nicht behoben bestätigt. PR #47: CI-geprüfte RTP-Caps-Korrektur; Pi-Wiederholung offen. PR #48: eigenständig kopierbarer A3b-Runner und redigierte Senderdiagnose, auf Pi genutzt. Direkte TCP-/mTLS-/ALPN-/Client-Pin-Prüfung und Offer bestätigt; Android-ICE-Kandidatenerzeugung eingegrenzt, Alpha 10 auf main (PR #53). Gemeinsamer Medienempfang und native Netzwerkbindung/Cleanup noch nicht bestätigt; D10b/A3c folgen. Siehe ANDROID_A3B_MEDIA_LAB.md. Keine Produktfreigabe.

12.12.2026 – Alpha 13 / PR #56 gemergt: erster gemeinsamer Pi–Android-A3b-Medienlauf bestanden (25,0 fps, 47895 Audiosamples/s, Testton hörbar, direktes Host-ICE-Paar, Versuch 1, STOP/DONE, Exit 0). Pi-Rohvideo 398/15,760 s = 25,25/s. Native `gst_object_unref`-CRITICAL nach Cleanup bleibt offen; kein fehlerfreier nativer Abschluss bestätigt. Gesamt-A3b-Abnahme teilweise bestanden/offen. Mindestens einen weiteren unveränderten Gerätelauf erfassen, danach gezielte Cleanup-Diagnose und A3c/D10b vorbereiten. Wiederholbarkeit, ICE-Retry auf Gerät, native Netzbindung, Negativtests, WSS-Regression und Ressourcenprüfung offen. Keine Produktfreigabe. Details: [ANDROID_A3B_MEDIA_LAB.md](ANDROID_A3B_MEDIA_LAB.md).

12.12.2026 – PR #58 nach main gemergt (f8d2794, main 3b8aad4): Nutzer meldet zehn unmittelbar aufeinanderfolgende erfolgreiche A3b-Tests, jedoch GStreamer-CRITICAL bei allen zehn. Letztes Log babycam-A3b.p921O7VH.log: sämtliche TCP-/TLS-/ICE-Phasen, STOP/DONE, Exit 0; 16,455 s CONNECTED, 416 Video-Rohbuffer (25,28/s), 778 Audio-Rohbuffer (47,28/s), RTP-Buffer-/List-Ereignisse 484/829 (29,41/50,38/s). GStreamer-CRITICAL gst_object_unref ref_count > 0 nach Sender-Cleanup-Bestätigung. Neun weitere Läufe nur durch Nutzerbericht belegt; Einzelmesswerte und Hörbarkeit nicht separat protokolliert. TCP-Wiederstart und wiederholbarer Medienlauf in dieser Serie bestanden; ursprüngliches errno auf Pi nicht nachgewiesen. Native Ressourcenfreigabe weiterhin nicht bestanden, A3b-Gesamtabnahme offen. Nächster Schritt: ein separater Cleanup-Diagnoselauf (Runner-Modus cleanup, GDB, G_DEBUG=fatal-criticals), siehe ANDROID_A3B_RESTART.md. Keine Änderung der Medienpipeline oder Android-App, keine Produktfreigabe.

12.12.2026 – Cleanup-Diagnose nach PR #59 (main 2999326), Log babycam-A3b.T06xOuAM.log: Vorprüfung, TCP/mTLS/ALPN/Client-Pin, Offer/Answer, ICE/DTLS, MEDIA_STOP/CLEANUP/DONE und Sender-Cleanup-Bestätigung erreicht. G_DEBUG=fatal-criticals hält anschließend bei reproduziertem gst_object_unref-Critical (ref_count > 0) mit SIGTRAP im Python-Hauptthread an; Diagnose-Exit 255 erwartet, keine neue Medienfehlermeldung. Stack #4 libgstwebrtc.so (unbekannte Funktion), #5 g_object_unref, #6 PyGObject _gi.cpython-313-aarch64-linux-gnu.so (unbekannte Funktion), #10 _PyEval_FrameClearAndPop. Native Freigabe über GI während Python-Frame-Bereinigung belegt; konkretes Objekt, native Funktion und Verursacher (Anwendung, Binding oder Plugin) nicht bestimmt. Nächster Schritt: exakte installierte Paketversion und Build-ID des Plugins bestimmen, passende Debugsymbole verwenden, denselben cleanup-Lauf symbolisiert wiederholen. Keine Änderung der Referenzverwaltung, keine Warnungsunterdrückung, keine App-/PKI-/Pipeline-Änderung. TCP-Wiederstart 10/10 bleibt bestanden; native Cleanup-Abnahme offen.

12.12.2026 – PR #61 gemergt, native Ubuntu-/Trixie-WebRTC-CI und übrige PR-CI bestanden. Erster ARM64-Cleanup-Gerätelauf nach ICE-Ownership-Korrektur: babycam-A3b.IUZzt6LJ.log, Start 22:49:31 CET, Python 3.13.5, cryptography 43.0.0, GStreamer 1.26.2. ICE-Ownership `floating korrigiert`, mTLS/ALPN/Client-Pin, Offer/Answer, ICE/DTLS, MEDIA_STOP/CLEANUP/DONE und Sender-Cleanup-Bestätigung erreicht. CONNECTED 15,437 s, Rohvideo 390 (25,26/s), Rohaudio 727, RTP-Buffer-/List-Ereignisse 454/775 (kein Paket-/Versandnachweis). GDB meldet reguläres Ende des Inferiors, kein GLib-/GStreamer-CRITICAL und kein SIGTRAP im Log bei aktivem fatal-criticals. Lokale Korrektur erstmals auf Zielgerät wirksam bestätigt. Anschließend `No stack` und Runner Exit 1: bisheriger bedingungsloser Backtrace nach regulärem Prozessende ist ein Diagnosefehler, kein Beleg für Senderfehler. Diagnose künftig nur bei noch vorhandenen Inferior-Threads einen Backtrace ausgeben; --return-child-result bleibt, kein pauschales Ignorieren von Fehlercodes. Normale run-Pipeline und Ownership-Korrektur unverändert. Nächster Schritt: fünf unmittelbar aufeinanderfolgende normale A3b-Läufe mit Alpha 13; Exit 0, erfolgreicher Android-Test, hörbarer Testton und keine Critical-Meldung je Lauf. Bei Abweichung Logs sichern. Danach native Cleanup-Teilabnahme bewerten; vollständige Netzbindung, Negativtests, WSS-Regression, Ressourcen-/Langzeitprüfung und Produktfreigabe weiterhin offen.

12.12.2026 – normale Cleanup-Regression nach PR #61: laut Nutzer vier von fünf A3b-Läufen erfolgreich, dritter Lauf fehlgeschlagen (Tests 1/2/4/5 erfolgreich gemeldet, keine individuellen Logs/Messwerte). Log babycam-A3b.76v8Np5P.log, Start 22:56:28 CET, gleiche Modulhashes wie IUZzt6LJ (Logvergleich): TCP-Bind, mTLS/ALPN/Client-Pin, ICE-Ownership "floating korrigiert", Offer/Answer und ICE/DTLS CONNECTED erreicht. Nach 2,587 s CONNECTED: Rohbuffer Video 69, Audio 128, RTP-Buffer-/List-Ereignisse 81/136. Sender-CLEANUP erreicht, MEDIA_STOP: SIGNALING_EOF, Exit 1; keine GLib-/GStreamer-CRITICAL-Meldung, kein reguläres STOP/DONE. EOF besagt nur, dass der Sender das Ende des Signaling-Streams vor STOP beobachtete; Ursache und Android-Empfang nicht aus Pi-Log bestimmbar. Abbruch vor Abschluss der 15-s-Messung, möglicher Android-Fehler in Medienstart, Medienmessung oder Netzwerk-/Lifecycle-Wächter, nicht nachgewiesen. Android-Fehlermeldung/Screenshot des dritten Laufs fehlt; ggf. unverändert wiederholen und beim nächsten Fehler App-Diagnose und zugehöriges Pi-Log sichern. Keine Änderung der Medienpipeline, Sicherheitsregeln oder ICE-Ownership-Korrektur auf Verdacht. Die vier gemeldeten erfolgreichen Läufe und der warnungsfreie Abbruch stützen die Cleanup-Korrektur; fünf vollständig erfolgreiche Wiederholungen nicht erreicht, vollständige A3b-Abnahme und separate Ressourcenprüfung offen. Keine Produktfreigabe.

12.12.2026 – weitere zehn unveränderte A3b-Wiederholungen nach dem einzelnen SIGNALING_EOF-Abbruch laut Nutzer sämtlich erfolgreich. Damit Wiederholung 10/10 bestanden, normale Läufe seit ICE-Ownership-Korrektur insgesamt 14/15 erfolgreich (93,3 %, nur deskriptive Stichprobe). Keine neuen Einzellogs/Screenshots vorgelegt; separate Werte, Hörbarkeit, Exitcodes und Warnungsfreiheit für diese zehn Läufe nicht unabhängig verifiziert. Erster warnungsfreier GDB-Abschluss sowie warnungsfreier dokumentierter Abbruch bleiben belegt. Sporadischer SIGNALING_EOF nach 2,587 s weiterhin ungeklärter Befund, nicht erneut gemeldet; keine spekulative Korrektur. Prototypfortsetzung mit A3c (Renderer und Medienfrische) empfohlen; D10b kodierte Nutzdaten/Zeitbasis als nächster Kinderclient-Schritt. Native Ressourcen-/Langzeitprüfung, Netzbindung, Negativtests, WSS-Regression und vollständige A3b-Abnahme weiterhin offen. Keine Produktfreigabe. PR #62 bleibt offen; vor diesem Dokumentationsnachtrag waren WebRTC lab CI, Python CI und License inventory/SBOM erfolgreich.

12.12.2026 – Nutzerentscheidung: A3b als Entwicklungsmeilenstein abgeschlossen (letzte zehn Wiederholungen erfolgreich gemeldet, 14/15 seit ICE-Ownership-Korrektur); sporadischer SIGNALING_EOF und vollständige Sicherheits-/Netzpfad-/Negativ-/Ressourcen-/Langzeitabnahme weiter offen. Keine Produktfreigabe. A3c1 Alpha 14 implementiert: separater synthetischer Livebildtest mit Renderer, Frische-Gate, Vordergrund-/Audiofokus-Abbruch und unverändertem A3b-Transport; JVM-Tests und Geräteprüfplan ergänzt. Produkt-R20/DEGRADED benötigt frischen sitzungsgebundenen Status; nicht durch Labortest ersetzt. Detail-/Vollbild, vollständiger Hintergrundbetrieb und getrennte Produktmedienpfade bleiben offen. D10b folgt. Siehe [ANDROID_A3C_LIVE_PREVIEW.md](ANDROID_A3C_LIVE_PREVIEW.md). CI und Gerätetest offen, kein Release.


13.12.2026 – Alpha 16 (Merge PR #65, b39d216b8dd9): Android Prototype CI, Identity Update Regression, Python CI, License/SBOM sowie Android GitHub Prerelease #18 erfolgreich. Nutzer meldet alle drei vorgesehenen A3c-Regressionstests bestanden (reguläres Ende, manueller Medienabbruch, erneute Sitzung); bei manuellem Abbruch ausdrücklich Sender-Cleanup bestätigt und Runner exit=0. Damit ist der Alpha-15-Abbruchfehler im Gerätetest behoben; synthetische A3c1-Regression bestanden. Keine neuen Einzelprotokolle, Werte oder Screenshots für Alpha 16 vorgelegt; keine unabhängige Prüfung dieser. Separate Negativfälle (früher Abbruch, ausbleibendes DONE, Netzverlust, Hintergrund/Audiofokus), native Langzeit-/Ressourcen- und Sicherheitsabnahme sowie Produkt-R20 bleiben offen; nicht als bestanden gewertet. WSS-Interop changedRouteClosesSessionAndRecovers scheiterte beim Alpha-15-Prerelease #17 sporadisch (Assertion in awaitState); potenzielle Zeitstempel-Race in SessionSupervisor noch nicht nachgewiesen oder behoben. Erfolgreicher Alpha-16-Build allein widerlegt sie nicht. Empfohlener nächster Schritt: getrennte WSS-Ursachenanalyse mit reproduzierbaren Regressionstests und Diagnose, danach D10b (kodierte Nutzdaten/Zeitbasis) und weitere A3c2-/Produktintegration. Kein Pi-/PKI-Update für Alpha 16; keine Produktfreigabe.


15.12.2026 – D10c Runtime: lokale Encoderübergabe auf Pi bestanden (1973 H.264-AUs, 3875 Opus-Pakete an Senke, keine Gate-/PCM-Fehler; Gesamtlauf teilweise bestanden wegen einmaliger Motion-Recovery). Ursache der Startauffälligkeit offen. Runtime-WebRTC-Adapter und Loopback-Prüfsenke implementiert im PR #86. Native Loopback-Prüfung mit exakter RTP-PTS-Zuordnung, Wiederanlauf und Ressourcenverbrauch offen, anschließend authentifizierte IPC-Sitzungssteuerung, Android-Frische/Alarm, R20-Status und R21. Kein Merge/Release/Deployment.


15.12.2026 – D10c: authentifizierter Android-Runtime-Einmalvergleich implementiert (PR #86): vorhandene PKI/ALPN/Alpha-28, Core als Subprozess, lokaler Prime, RuntimeWebRtcOutput, konkrete IPC-Generationen und Alive-Lease. CI und native 15-/60-s-Prüfung offen, anschließend STOP-/Verlust-/READY-/Autorisierungsfälle. Kontinuierlicher Vergleich noch kein ereignisgesteuerter Empfang und keine R20/R21-/Alarmabnahme. Produkt-Sitzungsbesitzer in Core/Status ohne RTP folgen. Keine weiteren Loopback-Hardwaretests.

15.12.2026 – D10c Rückstauregression: Schritt 1 separate Video-/Audio-appsrc-Worker im Android-Vergleich implementiert, bestehende 5-ms-Abfrage und Autorisierung unverändert. Native 15-s-Wiederholung offen; Schritt 2 Producer-Weckung und gegebenenfalls Gate-/IPC-Optimierung separat. Keine Produktabnahme.

15.12.2026 – D10c Rückstauregression: Schritt 2 trackbezogene Producer-Weckung mit 100-ms-Leerlauf-Fallback implementiert; 5-ms-Retry nur bei pending AU, keine Änderung an Autorisierung oder Fristen. 15-s-Android-Prüfung offen, anschließend bei weiterem Videoengpass Stufendiagnose/RTP-IPC-Performanceanalyse. R20/R21-Produktverhalten offen.

15.12.2026 – D10c: Schritt 5a optionale Stufen-/RTP-/IPC-Profilierung und finaler CPU/RSS/Temperatur-Snapshot implementiert. Native 15-s-Prüfung mit --profile-transport offen. Nach Messung gezielte Optimierung 5b, keine Sicherheitsgrenzen lockern. Referenzvergleich und Dauerläufe offen; Runtime-Profile derzeit 15/60 s.

16.12.2026 – D10c: Referenzserie 3x15 s und 1x60 s bestanden. Motion-Isolationslabor --lab-no-motion implementiert; native A/B-Prüfung mit Profilierung offen. VOX und Freigabeprüfungen unverändert, Startup-Timeout als Störfaktor. Weitere Optimierung erst nach Messung.

16.12.2026 – Motion-Isolation 3x15 s mit Profilierung: 0/3 bestanden, CPU 153,5–158,7 %, fünf Video-AUs, 0 vollständige Bilder; gleicher runtime_appsrc_full. 60-s-Variante entfällt. CI 628 Tests in 3.11, beide Python-Jobs bestanden. Nächster vorgeschlagener Kontrolllauf ohne Profilierung bei deaktivierter Motion, danach gezielte Fragment-/Marker- und native downstream-Diagnose; VOX-Isolation als weiterer Lastvergleich offen.

16.12.2026 – Motion-Isolation ohne --profile-transport: 0/3 bestanden; je 5 Video-AUs, 56/61/60 Android-RTP, kein vollständiges Bild, runtime_appsrc_full. Profilierung nicht notwendige Fehlerbedingung. Weitere unveränderte Tests entfallen. Nächster Vorschlag: begrenzte RTP-Fragment-/Marker-Diagnose der ersten AUs im Runtime- und Referenzsender, danach native Downstream-/VOX-/Zeitbasisprüfung nach Befund.

16.12.2026 – D10c: gemeinsame begrenzte RTP-Fragmentdiagnose --trace-fragments in Referenz- und Runtime-Runner implementiert. Native Vergleichstests 15 s offen, ohne große Profilierung, Runtime zunächst --lab-no-motion. Auswertung vor weiterer Optimierung; keine Änderung der Sicherheitsgrenzen.

16.12.2026 – Fragmentvergleich native Diagnose funktioniert: Referenz 15 s bestanden, Runtime 0/1; erste IDR 46 RTP, 34 zugelassen, 12 einschließlich Marker verworfen nach runtime_appsrc_full (+282 ms). Bereits Prime bei 29/29 RTP 47,608 vs 12,758 ms. Relative Video-PTS unauffällig. Nächster Vorschlag: kontrollierte VOX-Isolation bei weiter aktiver ALSA-/Opus-/Audioübertragung, ehrlichem Status und unveränderter Medienautorisierung; danach gezielte native/Thread-CPU-/A-V-Startdiagnose nach Befund. Keine Laufzeitänderung.

16.12.2026 – VOX-Isolationslabor --lab-no-vox implementiert, unabhängig von Motion-Isolation. Native 15-s-Fragmentmessung mit beiden Analysen deaktiviert offen. Keine Freigabe-/Sicherheitsänderung; frühere Opus-Vorbereitung beim Vergleich berücksichtigen.

16.12.2026 – VOX-Isolation nativ funktional bestätigt, 15-s-Medientest I8RrTgxJ fehlgeschlagen: Prime mittlerer Fragmentabstand 1,693 ms statt 1,700 ms, erste IDR 305,535 ms statt 317,454 ms bei jeweils 46 RTP, 37 zugelassen/9 inkl. Marker verworfen, kein vollständiges Bild. Motion/VOX nicht notwendige Fehlerbedingungen. Nächster Vorschlag: gemeinsame begrenzte Callback-/Thread-/native Zeitdiagnose beider Sender, besonders Prime, danach ggf. A/V-Startkoordination. Keine weiteren unveränderten Tests.

16.12.2026 – Nutzerauftrag Referenz-Startreihenfolge umgesetzt als --lab-reference-start (Vorlauf ohne laufende Runtime, Kamera nach READY, Capture nach erstem Video-Push). Gestufte Grants und Sicherheitsgrenzen unverändert geprüft, native Prüfung offen. Zunächst beide Analysen aus und Fragmenttrace, danach ggf. mit Analysen.

16.12.2026 – Referenzstart nativ bestätigt (lVn2hZhd): Prime bei 24 RTP von 38,943 auf 9,793 ms, erste acht Live-AUs mit Sink-Marker, Android 13 vollständige/5 dekodierte Frames. Beide Tracks gestartet, danach weiterhin runtime_appsrc_full bei +767 ms ab erster AU. Kein bestandener Test. Nächster Vorschlag: begrenzter Trace bis über zweite IDR plus gemeinsame relative Audio-Startup-Marken/Phasenmessung; Ursache nach Audiostart offen, kein weiterer unveränderter Dauerlauf. Keine Sicherheitsänderung.

16.12.2026 – alle fünf angeforderten Diagnoseerweiterungen implementiert: 32 Live-AUs, Capture-/Opus-/Audio-RTP-/IPC-Zeitmarken, CPU-Phasen und erste Blockade/endgültiger Kapazitätsfehler je Track. Native Wiederholung mit Referenzstart und beiden Analysen deaktiviert offen. Keine Sicherheits- oder Startfolgeänderung.

### D10c – N1 bis N3

- [ ] Vergleich, Widerruf und Dauertest auf Pi Zero 2 W mit Android gemäß CHILD_WEBRTC_D10C_PERFORMANCE.md dokumentieren. Python bleibt bis zur Auswertung Standard.

- [ ] D10c N1.1 auf dem Pi wiederholen und Fehler 16 nach Zeitversatz, PTS-Zuordnung und Freigabezustand unterscheiden.

- [ ] N1.2 auf Zielhardware prüfen. Nach Einordnung der Kapazitätssperren den nativen Laborlauf mit unveränderten Grenzen vergleichen.

- [ ] N3.1 mit fünf nativen C1-Läufen prüfen, insbesondere STOP bei paralleler Audio- und Videoübergabe. Danach 60-s-Test.

- [ ] N4 mit INMP441 und Android prüfen, A/B-Vergleich, VOX, XRUN, Widerruf und STOP gemäß CHILD_WEBRTC_D10C_PERFORMANCE.md. ICE-Paarprüfung separat offen.
