# A3c – synthetisches Livebild und Medienfrische

Stand: 12.12.2026. **A3b auf Nutzerentscheidung als Entwicklungsmeilenstein
abgeschlossen.** Letzte zehn normale Läufe laut Nutzer erfolgreich, seit
ICE-Ownership-Korrektur 14/15. Sporadischer SIGNALING_EOF bleibt dokumentiert.
PR #62 gemergt (main 929155c); native und Python-CI vorher erfolgreich.
Offene Sicherheits-/Netzpfad-/Negativ-/Ressourcen-/Langzeitprüfungen und
WSS-Regression werden nicht als bestanden gewertet. Keine Produktfreigabe.

## A3c1 – implementiert, Geräteprüfung offen

Alpha 14 (VersionCode 14), bestehender A3b-Modus unverändert verfügbar.
A3c separater expliziter Test in Einstellungen/Diagnose, Dialog im Vordergrund,
synthetischer Ball 320x240 bei 25 fps und 440-Hz-Ton. Derselbe Pi-Sender,
dieselbe PKI, dieselbe Authentifizierung und SDP-/ICE-/RTCStats-Paarprüfung.
Keine neuen Berechtigungen, keine Aufnahme, keine Kamerabilder, kein
STUN/TURN, keine Server-/Protokolländerung.

Renderer: WebRTC SurfaceViewRenderer mit gemeinsamem EGL-Kontext zur
Decoderfactory, Seitenverhältnis beibehalten, nicht spiegeln. Frame-Gate
erst nach vollständigem gültigem RTCStats-Report und nachgewiesenem
Video-/Audiofortschritt; keine Anzeige vorher. Einmaliger FrameListener
mit scale=0 (kein Bitmap) je UI-Takt, maximal ein ausstehender Callback.
Zähler/monotone Zeiten, kein Bildexport. Renderer-Thread-Fortschritt ist
kein Nachweis tatsächlicher Bildschirmpixel oder der AV-Latenz; manuelle
Sichtprüfung erforderlich.

Frische ausschließlich für das kontinuierliche synthetische Testprofil:
- Sink-/Framefortschritt spätestens 1000 ms, Rendererfortschritt 1500 ms.
- Vollständige gültige Paar-/Medienstatistik und getrennte Fortschritte
  H264-Frames, Opus-Samples, Opus-RTP-Pakete spätestens 2500 ms.
- Stats-Abfrage im A3c-Test alle ca. 500 ms, UI-Prüfung ca. 100 ms,
  vorhandener Netzwerk-/Gesamtfrist-Wächter ca. 200 ms.
- Fristen sind monotone Beobachtungsfristen am Empfänger, keine Aufnahmezeit
  oder garantierte Echtzeitgrenze. UI-/Native-Thread-Blockaden bleiben
  mögliche Verzögerungsursache. Kein verspätetes Wiederfreigeben nach Ablauf.
- Bei Fehler keine neuen Frames weitergeben, schwarzer/diagnostischer
  Platzhalter und ClearImage; Test abbrechen, nicht neu verbinden.
- Audiofokus nur für A3c: temporär Medienausgabe, bei Verlust (auch Duck)
  abbrechen; keine automatische Fortsetzung, keine Lautstärkeänderung.
  Vordergrund/Dialog/Page-Lifecycle: onPause/onStop/Schließen abbrechen.
- EGL/Renderer Main-Thread, Peer/Decoder/Track Worker; Sink vor
  Peer-/Factory-Release entfernen, danach Renderer/EGL/Audiofokus
  freigeben. Max. 5 s Wartefrist der Main-Operationen, bei ungeklärtem
  Cleanup weitere native Tests bis Prozessneustart sperren.
- A3b-Ratenlimits, Signaling-Fristen, Netzwerkprüfung, ICE-Retry,
  Zertifikat-Pins und native ICE-Ownership bleiben unverändert.

A3c1 bricht bei Fehler eines Mediums den synthetischen Test ab. Dies ist
ausdrücklich **kein R20-Produktverhalten**: im Produkt soll bei isoliertem
Ausfall der andere Medienpfad weiterlaufen. Der 1-s-DEGRADED-Alarmfilter
benötigt einen frischen sitzungsgebundenen Produktstatus, nicht künstlich
aus A3b-RTCStats abgeleitete DEGRADED-Meldungen. Bestehende WSS-/Simulations-
und Link-/Akku-/kritische Alarme unverändert. A3c2: Detail-/Vollbild,
Hintergrund-/Audiofocus-Lebenszyklus weiter prüfen, R20-Filter mit geeignetem
Statusvertrag, getrennte Pfade und echte Medienfreigabe später integrieren.
Keine Aussage über vollständige native WLAN-Bindung.

## Prüfplan

JVM: Gate vor gültigem Start/ nach Close, 999/1000-ms-Grenze,
Rendererstall, unveränderte Video-/Audiozähler, fehlende Stats,
Zählerregression, Fokusverlust, gesunde Fortschritte. CI und Geräteprüfung
nach Implementierung offen.

Gerät (Alpha 14 nach Merge/manuellem Prerelease, vorhandene Pi-Software):
1. A3b-Regressionslauf mit hörbarem Ton, Exit 0 und keine Criticals.
2. A3c in Einstellungen -> Diagnose -> synthetisches Livebild wählen;
   bestehenden einmaligen Pi-Sender wie zuvor starten. Schwarz bis
   verifiziertes Medium; bewegter Ball im vollständigen 4:3-Bild,
   hörbarer Ton, LIVE-Synthetisch, Rendererfortschritt, 15-s-Erfolg.
   Nach Ende schwarz, kein letztes Standbild, Pi Exit 0 ohne Critical.
3. Je separatem A3c-Lauf während LIVE Dialog schließen, App in Hintergrund
   bringen oder Audiofokus verlieren: sofortige Sperre, keine Wiederaufnahme,
   Sender-EOF/Exit 1 erwartet bei absichtlichem Abbruch, keine Criticals.
4. Sender stoppen oder WLAN abschalten im Test: keine alte Liveanzeige,
   Abbruch, Screenshot/Fehlerphase, Pi-Log. Unabhängige Audio-/Video-
   Stall- und Frist-/Routenmessung später getrennt instrumentieren.
5. Wiederholungen und WSS-Regression, Ressourcen/Temperatur und
   vollständige native Routen-/Sicherheitsprüfung vor Produktfreigabe.

Kein Release/Merge durch diesen Entwicklungsbranch. Keine neue PKI.
Quellreferenz Renderer-API:
https://webrtc.googlesource.com/src/+/refs/heads/main/sdk/android/api/org/webrtc/SurfaceViewRenderer.java

Nachtrag Implementierung: Vorschau passt die Höhe an die Fenstergröße an;
Renderer WRAP_CONTENT/zentriert statt erzwungener zwei fester Dimensionen.
AudioTrack-Ausgabe wird im A3c-Messfenster zusätzlich fortlaufend geprüft.
Erfolg schließt das Frische-Gate atomar; bei nicht bestätigtem nativen
Peer-/Decoder-Cleanup bleibt der gemeinsame EGL-Kontext bis Prozessneustart
unangetastet, Audiofokus wird abgegeben und weitere Tests gesperrt.

## Alpha 15 – Abschlussdiagnose

Alpha 14: sichtbarer Testball und hörbarer Testton mit regulärem Ende am Gerät bestätigt (12.12.2026); direkter Host-ICE-Pfad, 25 FPS, 47953 Audiosamples/s, Sender exit=0. Alpha 15 aktualisiert die Audio-Diagnose nach dem nativen Cleanup und trennt Erfolg, Abbruch und Fehler in der Vorschau. Keine Änderung der Medienpipeline oder PKI. Regressionstest am Gerät und CI noch offen.

## Alpha 16 – kontrollierter Benutzerabbruch

12.12.2026: Alpha 15 (Build 077782e22fa9) regulärer Gerätetest laut Nutzer 16/16 bestanden. Manueller Abbruch: Bild/Ton beendet, App bedienbar; Dialog verschwindet, RENDER_SURFACE_LOST, Audio Starts=1/Stopps=1/aktiv=false/Fehler=0 laut Screenshot. Pi-Log babycam-A3b.wrWN61hm.log: ICE/DTLS verbunden, 7,619 s CONNECTED, CLEANUP erreicht, MEDIA_STOP SIGNALING_EOF, Exit 1; kein bestätigter Sender-Cleanup. Test 2 nicht bestanden, Test 3 zurückgestellt.

Alpha 16: Dialogbutton ohne automatische Dismiss-Funktion, während Abbruch deaktiviert, nach Abschluss Schließen. Zurück-/Außentipp schließt den laufenden Dialog nicht; Lifecycle-Hintergrund bleibt erzwungener Abbruch. Worker unterscheidet Abbruch vor geprüfter Medienphase (lokal, kein bestätigter Sender-Cleanup) und während geprüfter Medienmessung (ein STOP/DONE, 5-s-Deadline mit Socket-Wächter, kein verkürzter 15-s-Erfolg). Netzwerk-/Frischeprüfung bis zum Schließen des Gates und Netzwerk-/Gesamtfrist während STOP/DONE bleiben aktiv. Fehler oder fehlendes DONE nicht als Erfolg ausgeben. Pi-Sender und PKI unverändert; vorhandenes DONE folgt erst nach Sender-Cleanup. Audio-Snapshot nach lokalem Cleanup bleibt erhalten. WSS-Zeitstempel-Risiko getrennt offen.

Neue JVM-Tests: Phasenwechsel, mehrfacher/später Abbruch, STOP/DONE, EOF/falsche Nachricht, Prüfung vor Schreib-/Leseoperation. Android-/native Geräteintegration noch nicht nachgewiesen. Geräteprüfung nach Merge und manuellem Prerelease: reguläres Ende, Abbruch während sichtbarer Wiedergabe (Exit 0 nur bei bestätigtem DONE), erneuter Test im gleichen Prozess; außerdem Abbruch vor Medienstart, WLAN-Verlust, Hintergrund und fehlendes DONE als getrennte Negativfälle. Bei fehlendem DONE oder lokalem Cleanup keine erfolgreiche Abnahme. Keine Produktfreigabe.


13.12.2026 – Alpha 16 (Merge PR #65, b39d216b8dd9): Android Prototype CI, Identity Update Regression, Python CI, License/SBOM sowie Android GitHub Prerelease #18 erfolgreich. Nutzer meldet alle drei vorgesehenen A3c-Regressionstests bestanden (reguläres Ende, manueller Medienabbruch, erneute Sitzung); bei manuellem Abbruch ausdrücklich Sender-Cleanup bestätigt und Runner exit=0. Damit ist der Alpha-15-Abbruchfehler im Gerätetest behoben; synthetische A3c1-Regression bestanden. Keine neuen Einzelprotokolle, Werte oder Screenshots für Alpha 16 vorgelegt; keine unabhängige Prüfung dieser. Separate Negativfälle (früher Abbruch, ausbleibendes DONE, Netzverlust, Hintergrund/Audiofokus), native Langzeit-/Ressourcen- und Sicherheitsabnahme sowie Produkt-R20 bleiben offen; nicht als bestanden gewertet. WSS-Interop changedRouteClosesSessionAndRecovers scheiterte beim Alpha-15-Prerelease #17 sporadisch (Assertion in awaitState); potenzielle Zeitstempel-Race in SessionSupervisor noch nicht nachgewiesen oder behoben. Erfolgreicher Alpha-16-Build allein widerlegt sie nicht. Empfohlener nächster Schritt: getrennte WSS-Ursachenanalyse mit reproduzierbaren Regressionstests und Diagnose, danach D10b (kodierte Nutzdaten/Zeitbasis) und weitere A3c2-/Produktintegration. Kein Pi-/PKI-Update für Alpha 16; keine Produktfreigabe.


13.12.2026 – Nutzerentscheidung: lokale Pi-Decodierung als Abnahme verworfen (D10b.4a r2 video appsrc 4/4 AUs, 34754 Byte, 9 Pushes/4 Frames; Audio 32 Pakete/30720 Samples, RTP-Deltas 648/960; beide Cleanups bestätigt, Exit 1; kein Nachweis dauerhafter Senderüberlast). PR #72 ohne Merge geschlossen. D10b.4b lokaler Rundlauf entfällt zugunsten D10c direkter Android-Gerätetest. Vorherige Quellen-/Zeit-/Übergabeabnahmen bleiben gültig. Kein Pi-Decoder im neuen Sender. AV-Sync-/Opus-Priming, Sicherheits-/Netz-/Negativ- und Produktabnahme bleiben offen. Alpha 17 separater realer Laborpfad, siehe CHILD_WEBRTC_D10C.md.
