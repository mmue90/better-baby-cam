# Entwicklungsplanung

Keine Termine festgelegt. Alle Phasen offen.

1.  Hardwarevalidierung: Pi, Kamera, I²S, UPS-Revision, mechanische Passprobe der beschlossenen Direktmontage (T20), Strommessung und GPIO. Gate: bestandene Passprobe, stabile Versorgung und Sensorzugriffe.
2.  Lokale Erkennung: Dualstream, Bewegung, VOX, IR-Steuerung zunächst ohne Einsatz am Kind. Gate: reproduzierbare Ereignisse.
3.  Medien: H.264/Opus/WebRTC im isolierten Testnetz, Zeitstempel und Latenz. Gate: gewähltes Kamerabildfeld stabil, keine Medien im Leerlauf.
4.  Sicherheit und Netz: Pairing, Authentifizierung, mDNS, Direkt-AP, Relay. Gate: negative Sicherheitstests und Offlinebetrieb.
5.  Zuverlässigkeit: Heartbeats, Watchdogs, Akkustatus, Fehlerbehandlung. Gate: Ausfalltests bestanden.
6.  Elternclient und App: Hardwareauswahl, Mehrkamera, Alarmierung, Android; iOS separat.
7.  Integration: Laufzeit, repräsentative Betriebsprofile, thermische/elektrische/photobiologische Prüfung. Gate: dokumentierte Abnahme; bis dahin Laborprototyp.

Abhängigkeiten: Stromversorgung vor Akkutests; Protokoll und Rollen vor produktiver App; IR-Sicherheitsbewertung vor Einsatz am Kind.

### Android-Teilplanung (Phase 6)

A1: SDK/AAR/Codec/FGS-Spike und Simulator, A2: Discovery/Pairing/Protokoll, A3: Medien und Ereignisse, A4: Mehrkamera/Alarme/Hintergrund, A5: DIRECT/Relay, A6: Härtung und reale Gerätematrix. Gate je Schritt: zugehörige Tests dokumentiert; Freigabe erst nach T23–T35 sowie T37/T38 und relevanten Systemtests. A1 parallel zur Kinderclient-Entwicklung möglich, A2 abhängig von O05/O11. Siehe [Android-Testplan](ANDROID_TESTPLAN.md).

A1/O21 teilweise umgesetzt: Android-Labor-Spike mit lokaler Simulation, Unit-Testcode, CI und GitHub-Prerelease-Workflow (D16). CI und erster manueller Android-Labortest erfolgreich; A1-Gate bleibt offen bis vollständige Geräteprüfung und WebRTC-Interop. D16-Release-Anleitung in [ANDROID_RELEASE.md](ANDROID_RELEASE.md).

Alpha 2 (A1/A2, D19): zuerst gemeinsamer [Netzwerkvertrag](NETWORK_SECURITY_ALPHA2.md) und Review, dann externer Simulator und Android-mTLS/WSS-Transport getrennt entwickeln, Interop/Negativtests, echte WLAN- und Hintergrundtests. Produkt-QR-Pairing und WebRTC anschließend separat; kein produktiver Einsatz des Laborprofils.

Android Alpha 2: Abschnitt 1 Codec/Transport/Sitzung im Aufgabenbranch implementiert; danach Abschnitt 2 Zertifikatsverwaltung, Abschnitt 3 WSS/WLAN, Abschnitt 4 Discovery/UI, Abschnitt 5 Interop und Geräteprüfung, Abschnitt 6 Release. Keine Releasefreigabe in Abschnitt 1.

Android Alpha 2: Abschnitt 1 CI erfolgreich und gemergt laut Nutzer. Abschnitt 2 Laboridentität/TLS implementiert im Aufgabenbranch, Geräte-/Provider-Interop offen. Abschnitt 3: WSS/WLAN-Adapter, verbindliche Authentifizierung vor HTTP-Upgrade, Gesamtfristen und Sendepfad. Siehe [Laboridentität](ANDROID_LAB_IDENTITY.md).

Android Alpha 2: Abschnitt 2 gemergt; Abschnitt 3 WSS/WLAN, Sendepfad und manuelle Serverauswahl im Aufgabenbranch implementiert. Nächster Abschnitt 4: mDNS, Geräteverwaltung, UI und Diagnoseexport; danach integrierte Geräteprüfung/Release. [WSS-Anleitung](ANDROID_NETWORK.md).

Android Alpha 2: Abschnitt 3 gemergt (PR #17). Abschnitt 4 im Aufgabenbranch: Discovery/Bedienung, Alarmkategorie, Diagnoseexport. Abschnitt 5 zusätzliche automatisierte Integration, Geräteablauf und Ergebnisvorlage; reale Tests durch Nutzer offen. Nach dokumentiertem Labor-Gate Abschnitt 6 GitHub-Prerelease; produktives Pairing/WebRTC gesondert. [Geräteablauf](ANDROID_LAB_CHECKOUT.md).

Android Alpha 2: PR #24 gemergt. Weitere Integrationshärtung auf Aufgabenbranch, 0.1.0-alpha.2 / VersionCode 2 als signierte Testbasis vorbereitet (kein Abschluss des Labor-Gates). Reale Prüfungen A–J und T36/Obtainium nach manueller Nutzerveröffentlichung; produktive Medien und R20 gesondert.

## R21 – Erweiterung 07.12.2026

Mehr-Empfänger-Betrieb bereits in Medien-/Netzwerk-/Sicherheitsarchitektur einplanen, nicht erst bei der Elternclient-Oberfläche. Nach Ein-Empfänger-Laborstufe zwei autorisierte Sitzungen und Fehlerisolation integrieren; Ressourcen- und Sicherheitsmessungen mit zwei Elternclients vor Systemabnahme. R15 bleibt unverändert. Abnahme nach R21-Teilprüfungen in TESTPLAN.md.

## R22/R23 – 07.12.2026 (beschlossen)

Konfigurationsvertrag und Autorisierungsmodell vor Produkt-WLAN-/BLE-Integration festlegen; danach Profilwechsel/Rollback, physisches Setup und Erstkopplung. Elternclient und Android nutzen denselben Konfigurationsvertrag. Sicherheits-/Ressourcen- und Hardwaretests vor Abnahme. Kein Einsatz am Kind vor Validierung.

### Spätere Erweiterungen

R24 – Captive Portal zurückgestellt. Kein paralleler Portal-Spike und keine Portal-Abnahme im aktuellen Entwicklungsumfang. Entwurf erhalten; Portalpfad erst nach erneuter Nutzerentscheidung auswählen. R22/R23 dürfen dadurch nicht verzögert werden.

D9: D9a Sensormodusvergleich, D9b entfällt (keine konfigurierbare Auflösung), D9c feste Kamerakonfiguration/Motion, D9d H.264-Stopp/Status zurückgestellt, D9e gezielte Regression. Siehe CHILD_CAMERA_D9.md.

09.12.2026: D9e vor weiterer Prototypintegration, D9d bei relevantem Fehler erneut priorisieren. Elternclient/App: 1-s-DEGRADED-Alarmfilter getrennt von Status, Link und kritischen Fehlern umsetzen und testen (R08/R20).

09.12.2026: D9e 30-min-Regression vollständig gelaufen, 16 vollständige AV-Zyklen plus Abschlusszyklus, keine Prozess-/Komponenten-Recovery oder Pufferfehler, fünf bekannte kurze DEGRADED/STOPPING-Abweichungen (Runner Exit 1). Strikt teilweise bestanden, gemäß D9d-Rückstellung ausreichend zur Prototypfortsetzung; lokale Entwicklung vorläufig abgeschlossen, WebRTC-Laboranbindung als nächster Schritt. Bildqualität/Empfindlichkeit, isolierte VOX-Regressionsabdeckung, Stopp-Ereignisrandfall, Alarmregel, Netz-/Sicherheits-/Langzeitabnahme offen. Siehe CHILD_CAMERA_D9.md. Keine Produktfreigabe.

D10 (09.12.2026): [WebRTC-Labortransport](CHILD_WEBRTC_D10.md), D10a synthetischer H.264-/Opus-Transport, D10b kodierte Nutzdaten/Zeitbasis, D10c Ereignis-/Peer-Freigaben, D10d zwei Empfänger, D10e Interop/Sicherheit/Regression. D10a implementiert, native Prüfung offen. D9d zurückgestellt. Keine Produktfreigabe.

09.12.2026 Android: Alpha 2 als GitHub-Prerelease vorhanden; Obtainium-Installation laut Nutzer erfolgreich. UI nach APP_REQUIREMENTS.md in Laborstufe umgesetzt, A3a native WebRTC-Empfängerprobe. Nächste Stufen A3b synthetische authentifizierte D10a-Interop, A3c echte Medienfrische/Renderer/R20, A3d Produkt-Pairing/R21/Medienfreigabe. Bestehende Geräte-/Hintergrundtests bleiben offen, kein neues 72-h-Abnahmeziel. Version 0.1.0-alpha.3 vorbereitet, kein Release. [ANDROID_WEBRTC_LAB.md](ANDROID_WEBRTC_LAB.md).

## Lizenz- und Weitergabegate (10.12.2026)

Lizenzmodell GPLv3+/AGPLv3+/CC BY-SA beschlossen. Laufende Lizenzinventarisierung/SBOM in CI; tatsächliche Zielartefakte, vollständige Fremdhinweise, Quellcodezugang, AGPL-Netzwerkangebot, Patent- und Produktsicherheitsprüfung vor externer Verbreitung bzw. kommerziellem Vertrieb. Siehe LICENSING.md. Keine Änderung der technischen Meilensteine.

10.12.2026 Android A3b: synthetischer D10a-Sender mit direktem mTLS/ALPN, Android-Empfänger mit tatsächlichem Decode-Sink und Medien-/Routenstatistik, native Linux-Interop erfolgreich, Smartphone/Pi-Interop offen. Alpha 4 vorbereitet, kein Release. A3c Renderer/Medienfrische/R20 nach Gerätebefund; A3d Produktfreigaben/R21. [A3b](ANDROID_A3B_MEDIA_LAB.md).

10.12.2026 Android: PR #40 gemergt, Alpha 3 veröffentlicht. A3a lokale native Empfängerprobe laut Nutzer-Screenshot erfolgreich (Build eb28cf7403f7). A3b ist inzwischen implementiert und nach main gemergt (PR #44); native Linux-Interop bestanden. Android/Pi-Decode, native Netzpfadprüfung und übrige Gerätetests offen. Siehe ANDROID_TESTRESULTS.md.

10.–11.12.2026: Lokale Pi-WebRTC-Empfängeranalyse auf Nutzerwunsch eingestellt, Befund auf Pi nicht behoben bestätigt. PR #47: CI-geprüfte RTP-Caps-Korrektur; Pi-Wiederholung offen. PR #48: eigenständig kopierbarer A3b-Runner und redigierte Senderdiagnose, auf Pi genutzt. Direkte TCP-/mTLS-/ALPN-/Client-Pin-Prüfung und Offer bestätigt; Android-ICE-Kandidatenerzeugung eingegrenzt, Alpha 10 auf main (PR #53). Gemeinsamer Medienempfang und native Netzwerkbindung/Cleanup noch nicht bestätigt; D10b/A3c folgen. Siehe ANDROID_A3B_MEDIA_LAB.md. Keine Produktfreigabe.

12.12.2026 – Alpha 13 / PR #56 gemergt: erster gemeinsamer Pi–Android-A3b-Medienlauf bestanden (25,0 fps, 47895 Audiosamples/s, Testton hörbar, direktes Host-ICE-Paar, Versuch 1, STOP/DONE, Exit 0). Pi-Rohvideo 398/15,760 s = 25,25/s. Native `gst_object_unref`-CRITICAL nach Cleanup bleibt offen; kein fehlerfreier nativer Abschluss bestätigt. Gesamt-A3b-Abnahme teilweise bestanden/offen. Mindestens einen weiteren unveränderten Gerätelauf erfassen, danach gezielte Cleanup-Diagnose und A3c/D10b vorbereiten. Wiederholbarkeit, ICE-Retry auf Gerät, native Netzbindung, Negativtests, WSS-Regression und Ressourcenprüfung offen. Keine Produktfreigabe. Details: [ANDROID_A3B_MEDIA_LAB.md](ANDROID_A3B_MEDIA_LAB.md).

12.12.2026 – PR #58 nach main gemergt (f8d2794, main 3b8aad4): Nutzer meldet zehn unmittelbar aufeinanderfolgende erfolgreiche A3b-Tests, jedoch GStreamer-CRITICAL bei allen zehn. Letztes Log babycam-A3b.p921O7VH.log: sämtliche TCP-/TLS-/ICE-Phasen, STOP/DONE, Exit 0; 16,455 s CONNECTED, 416 Video-Rohbuffer (25,28/s), 778 Audio-Rohbuffer (47,28/s), RTP-Buffer-/List-Ereignisse 484/829 (29,41/50,38/s). GStreamer-CRITICAL gst_object_unref ref_count > 0 nach Sender-Cleanup-Bestätigung. Neun weitere Läufe nur durch Nutzerbericht belegt; Einzelmesswerte und Hörbarkeit nicht separat protokolliert. TCP-Wiederstart und wiederholbarer Medienlauf in dieser Serie bestanden; ursprüngliches errno auf Pi nicht nachgewiesen. Native Ressourcenfreigabe weiterhin nicht bestanden, A3b-Gesamtabnahme offen. Nächster Schritt: ein separater Cleanup-Diagnoselauf (Runner-Modus cleanup, GDB, G_DEBUG=fatal-criticals), siehe ANDROID_A3B_RESTART.md. Keine Änderung der Medienpipeline oder Android-App, keine Produktfreigabe.

12.12.2026 – Cleanup-Diagnose nach PR #59 (main 2999326), Log babycam-A3b.T06xOuAM.log: Vorprüfung, TCP/mTLS/ALPN/Client-Pin, Offer/Answer, ICE/DTLS, MEDIA_STOP/CLEANUP/DONE und Sender-Cleanup-Bestätigung erreicht. G_DEBUG=fatal-criticals hält anschließend bei reproduziertem gst_object_unref-Critical (ref_count > 0) mit SIGTRAP im Python-Hauptthread an; Diagnose-Exit 255 erwartet, keine neue Medienfehlermeldung. Stack #4 libgstwebrtc.so (unbekannte Funktion), #5 g_object_unref, #6 PyGObject _gi.cpython-313-aarch64-linux-gnu.so (unbekannte Funktion), #10 _PyEval_FrameClearAndPop. Native Freigabe über GI während Python-Frame-Bereinigung belegt; konkretes Objekt, native Funktion und Verursacher (Anwendung, Binding oder Plugin) nicht bestimmt. Nächster Schritt: exakte installierte Paketversion und Build-ID des Plugins bestimmen, passende Debugsymbole verwenden, denselben cleanup-Lauf symbolisiert wiederholen. Keine Änderung der Referenzverwaltung, keine Warnungsunterdrückung, keine App-/PKI-/Pipeline-Änderung. TCP-Wiederstart 10/10 bleibt bestanden; native Cleanup-Abnahme offen.

12.12.2026 – PR #61 gemergt, native Ubuntu-/Trixie-WebRTC-CI und übrige PR-CI bestanden. Erster ARM64-Cleanup-Gerätelauf nach ICE-Ownership-Korrektur: babycam-A3b.IUZzt6LJ.log, Start 22:49:31 CET, Python 3.13.5, cryptography 43.0.0, GStreamer 1.26.2. ICE-Ownership `floating korrigiert`, mTLS/ALPN/Client-Pin, Offer/Answer, ICE/DTLS, MEDIA_STOP/CLEANUP/DONE und Sender-Cleanup-Bestätigung erreicht. CONNECTED 15,437 s, Rohvideo 390 (25,26/s), Rohaudio 727, RTP-Buffer-/List-Ereignisse 454/775 (kein Paket-/Versandnachweis). GDB meldet reguläres Ende des Inferiors, kein GLib-/GStreamer-CRITICAL und kein SIGTRAP im Log bei aktivem fatal-criticals. Lokale Korrektur erstmals auf Zielgerät wirksam bestätigt. Anschließend `No stack` und Runner Exit 1: bisheriger bedingungsloser Backtrace nach regulärem Prozessende ist ein Diagnosefehler, kein Beleg für Senderfehler. Diagnose künftig nur bei noch vorhandenen Inferior-Threads einen Backtrace ausgeben; --return-child-result bleibt, kein pauschales Ignorieren von Fehlercodes. Normale run-Pipeline und Ownership-Korrektur unverändert. Nächster Schritt: fünf unmittelbar aufeinanderfolgende normale A3b-Läufe mit Alpha 13; Exit 0, erfolgreicher Android-Test, hörbarer Testton und keine Critical-Meldung je Lauf. Bei Abweichung Logs sichern. Danach native Cleanup-Teilabnahme bewerten; vollständige Netzbindung, Negativtests, WSS-Regression, Ressourcen-/Langzeitprüfung und Produktfreigabe weiterhin offen.

12.12.2026 – normale Cleanup-Regression nach PR #61: laut Nutzer vier von fünf A3b-Läufen erfolgreich, dritter Lauf fehlgeschlagen (Tests 1/2/4/5 erfolgreich gemeldet, keine individuellen Logs/Messwerte). Log babycam-A3b.76v8Np5P.log, Start 22:56:28 CET, gleiche Modulhashes wie IUZzt6LJ (Logvergleich): TCP-Bind, mTLS/ALPN/Client-Pin, ICE-Ownership "floating korrigiert", Offer/Answer und ICE/DTLS CONNECTED erreicht. Nach 2,587 s CONNECTED: Rohbuffer Video 69, Audio 128, RTP-Buffer-/List-Ereignisse 81/136. Sender-CLEANUP erreicht, MEDIA_STOP: SIGNALING_EOF, Exit 1; keine GLib-/GStreamer-CRITICAL-Meldung, kein reguläres STOP/DONE. EOF besagt nur, dass der Sender das Ende des Signaling-Streams vor STOP beobachtete; Ursache und Android-Empfang nicht aus Pi-Log bestimmbar. Abbruch vor Abschluss der 15-s-Messung, möglicher Android-Fehler in Medienstart, Medienmessung oder Netzwerk-/Lifecycle-Wächter, nicht nachgewiesen. Android-Fehlermeldung/Screenshot des dritten Laufs fehlt; ggf. unverändert wiederholen und beim nächsten Fehler App-Diagnose und zugehöriges Pi-Log sichern. Keine Änderung der Medienpipeline, Sicherheitsregeln oder ICE-Ownership-Korrektur auf Verdacht. Die vier gemeldeten erfolgreichen Läufe und der warnungsfreie Abbruch stützen die Cleanup-Korrektur; fünf vollständig erfolgreiche Wiederholungen nicht erreicht, vollständige A3b-Abnahme und separate Ressourcenprüfung offen. Keine Produktfreigabe.
