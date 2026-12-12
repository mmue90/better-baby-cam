# A3b – ICE-Agent-Referenzverwaltung

Stand: 12.12.2026. Nur synthetischer Labortransport. PR #60 dokumentiert den
vorherigen noch unsymbolisierten Stacktrace; diese Datei ergänzt den Befund
ohne Überschneidung mit dessen Änderungen.

## Gerätebefund und Upstream

Raspberry Pi OS Trixie arm64, gstreamer1.0-plugins-bad
1.26.2-3+rpt4+deb13u3, python3-gi 3.50.0-4+b1, Plugin-Build-ID
c72101042c70c7f31622b9e88e511d0bb0210c19. Passendes
gstreamer1.0-plugins-bad-dbgsym laut Nutzer-Paketabfrage verfügbar.
Symbolisierter GDB-Lauf babycam-A3b.oWm1wSht.log, Start 22:38:55 CET,
Critical 22:39:32.085 CET: STOP/DONE und Sender-Cleanup-Bestätigung,
16,454 s CONNECTED, Video-/Audio-Rohbuffer 416/775, RTP-Buffer-Ereignisse
484/826. Anschließend gst_object_unref ref_count > 0, erwarteter
SIGTRAP/Diagnose-Exit 255. Stack #4 gst_webrtc_bin_dispose,
../ext/webrtc/gstwebrtcbin.c:8781, #5 g_object_unref, #6 PyGObject,
#10 _PyEval_FrameClearAndPop.

Die [Upstream-Version 1.26.2, Zeile 8781](https://github.com/GStreamer/gstreamer/blob/1.26.2/subprojects/gst-plugins-bad/ext/webrtc/gstwebrtcbin.c#L8775-L8786)
gibt dort den internen ICE-Agenten frei. Der
[Upstream-Fix fbd5edbd6d63f4a3069d7f232214554c5493d0b4](https://github.com/GStreamer/gstreamer/commit/fbd5edbd6d63f4a3069d7f232214554c5493d0b4)
vom 22.10.2026 ([MR !12787](https://gitlab.freedesktop.org/gstreamer/gstreamer/-/merge_requests/12787))
beschreibt ausdrücklich, dass der Default-Agent in älteren Versionen eine
Floating Reference behält und PyGObject diese beim Propertyzugriff übernimmt,
obwohl webrtcbin sie benötigt. Fix: gst_object_ref_sink bei Konstruktion
des Standardagenten und bei Übergabe eines benutzerdefinierten Agenten.
Unser Sender liest ice-agent vor dem Offer, setzt ice-tcp=false und
add-local-ip-address. Fehlerbild, konkrete Zeile und Upstream-Fix stimmen
überein; Wirksamkeit der lokalen Korrektur auf dem Pi noch zu testen.

## Begrenzte lokale Kompatibilitätskorrektur

Kein Wechsel der Systembibliotheken, kein Patch der installierten Binärdatei.
Für das bestehende Linux/CPython-Labor wird unmittelbar vor dem ersten
GI-Zugriff auf den Standard-ICE-Agenten dessen Floating Reference über die
öffentliche GObject-C-API normalisiert:

1. Nur ein lebendes webrtcbin in NULL vor Verbindungsaufbau zulassen.
2. C-Zeiger aus dem PyGObject-Capsule mit PyCapsule_GetPointer (keine
   Adressarithmetik, keine internen Objektlayouts).
3. g_object_get dupliziert eine temporäre native Referenz auf ice-agent,
   ohne vorher einen Python-Wrapper zu erzeugen.
4. Falls floating: g_object_take_ref wandelt die Floating Reference in
   eine normale Referenz um, ohne weitere Referenz hinzuzufügen.
5. Nur die temporäre g_object_get-Referenz mit g_object_unref freigeben.
   Die ursprüngliche webrtcbin-Referenz bleibt erhalten.
6. Erst danach wie bisher über GI TCP deaktivieren und lokale IP setzen.

Bei bereits korrigierten Bibliotheken bleibt die Referenz unverändert.
Kein manuelles unref auf GI-Wrapper, keine permanente Zusatzreferenz.
ctypes-Brücke ist bewusst klein und auf diesen Standardagenten beschränkt;
kein Workaround für den ebenfalls upstream korrigierten Custom-Agent-Setter,
den wir nicht verwenden. Voraussetzung GLib mit g_object_take_ref
(seit 2.70), PyGObject-Capsule, Linux CPython; fehlende Schnittstelle führt
zum kontrollierten Laborabbruch. Native ARM64-Prüfung steht aus.
Langfristig nach verfügbarer kompatibler Distribution-Korrektur entfernen,
nach erneuter Regression. Keine Änderung an der lokalen IP-Bindung,
mTLS/ALPN/Pins/SDP, Medienraten, Testfristen oder Android-App.

Kanonischer Simulator-Sender und child-client-Spiegel bytegleich.
Gemeinsame Peer.bind_local_ice-Methode auch im nativen A3b-CI-Empfänger.
Neue native Regression in Ubuntu und Debian Trixie: drei frische
webrtcbin-Objekte, Normalisierung zweimal (idempotent), Agent bleibt nach
Python-Wrapper-Freigabe lebend und wird bei webrtcbin-Freigabe zerstört.
G_DEBUG=fatal-criticals für diesen Test und die native mTLS-Integration,
Core-Limit 0. Warnung ist damit echter CI-Fehler, nicht unterdrückt.
CI und Pi-Prüfung offen.

## Zielgerät

Nach Merge PC main aktualisieren und nur child-client synchronisieren.
Android Alpha 13 und vorhandene PKI unverändert. Zunächst ein cleanup-Lauf
mit bestehendem GDB-Modus und Debugsymbolen. Erwartung: ICE-Ownership-
Meldung "floating korrigiert" (oder "bereits normal"), STOP/DONE, reguläres
Prozessende ohne Critical/SIGTRAP; GDB kann bei regulärem Ende "No stack"
melden. Anschließend mindestens mehrere normale Wiederholungen mit
Medienprüfung, Exit 0 und ohne native Warnung. Vorher kein Abschluss der
Cleanup-Abnahme; Netzpfad-/Negativtests, WSS-Regression, Ressourcenprüfung
und A3b-Gesamtabnahme bleiben offen. Keine Produktfreigabe.

12.12.2026 – PR #61 gemergt, native Ubuntu-/Trixie-WebRTC-CI und übrige PR-CI bestanden. Erster ARM64-Cleanup-Gerätelauf nach ICE-Ownership-Korrektur: babycam-A3b.IUZzt6LJ.log, Start 22:49:31 CET, Python 3.13.5, cryptography 43.0.0, GStreamer 1.26.2. ICE-Ownership `floating korrigiert`, mTLS/ALPN/Client-Pin, Offer/Answer, ICE/DTLS, MEDIA_STOP/CLEANUP/DONE und Sender-Cleanup-Bestätigung erreicht. CONNECTED 15,437 s, Rohvideo 390 (25,26/s), Rohaudio 727, RTP-Buffer-/List-Ereignisse 454/775 (kein Paket-/Versandnachweis). GDB meldet reguläres Ende des Inferiors, kein GLib-/GStreamer-CRITICAL und kein SIGTRAP im Log bei aktivem fatal-criticals. Lokale Korrektur erstmals auf Zielgerät wirksam bestätigt. Anschließend `No stack` und Runner Exit 1: bisheriger bedingungsloser Backtrace nach regulärem Prozessende ist ein Diagnosefehler, kein Beleg für Senderfehler. Diagnose künftig nur bei noch vorhandenen Inferior-Threads einen Backtrace ausgeben; --return-child-result bleibt, kein pauschales Ignorieren von Fehlercodes. Normale run-Pipeline und Ownership-Korrektur unverändert. Nächster Schritt: fünf unmittelbar aufeinanderfolgende normale A3b-Läufe mit Alpha 13; Exit 0, erfolgreicher Android-Test, hörbarer Testton und keine Critical-Meldung je Lauf. Bei Abweichung Logs sichern. Danach native Cleanup-Teilabnahme bewerten; vollständige Netzbindung, Negativtests, WSS-Regression, Ressourcen-/Langzeitprüfung und Produktfreigabe weiterhin offen.

### Gerätebefund und Diagnosekorrektur

Geänderte Geräte-SHA256 laut Log (kein unabhängiger Git-Bytevergleich):
webrtc_lab.py a33591317a06c8ea1f1ba3d3ba5a2964e524dfae1422dc36a862c80bca29d3fd,
webrtc_sender.py acd4deae861d2cad44efa697057011487e4629acb4054521612ee641c1f812c1.
Vorherige übrige Modulhashes unverändert.

Der GDB-Befehl wird in eine kleine lokale Kommandodatei ausgelagert.
Nur wenn der Inferior noch Threads besitzt, wird der Backtrace ausgeführt.
Erfordert GDB mit Python-Unterstützung; keine weiteren Pakete auf dem Pi
vorausgesetzt außer vorhandenem kompatiblen GDB. Diagnose bleibt fatal
bei Critical, keine Unterdrückung und kein Weiterlaufen nach SIGTRAP.
--return-child-result bleibt aktiv. Native Ubuntu-CI prüft die tatsächliche
Kommandodatei mit regulärem Exit 0, regulärem Exit 7 und gestopptem
SIGTRAP-Prozess (Backtrace und Fehlercode). CI der neuen Diagnoseänderung
noch offen. Für die nächsten normalen run-Tests ist diese Diagnoseänderung
nicht erforderlich. Kein App-Update, keine PKI-Änderung.

12.12.2026 – normale Cleanup-Regression nach PR #61: laut Nutzer vier von fünf A3b-Läufen erfolgreich, dritter Lauf fehlgeschlagen (Tests 1/2/4/5 erfolgreich gemeldet, keine individuellen Logs/Messwerte). Log babycam-A3b.76v8Np5P.log, Start 22:56:28 CET, gleiche Modulhashes wie IUZzt6LJ (Logvergleich): TCP-Bind, mTLS/ALPN/Client-Pin, ICE-Ownership "floating korrigiert", Offer/Answer und ICE/DTLS CONNECTED erreicht. Nach 2,587 s CONNECTED: Rohbuffer Video 69, Audio 128, RTP-Buffer-/List-Ereignisse 81/136. Sender-CLEANUP erreicht, MEDIA_STOP: SIGNALING_EOF, Exit 1; keine GLib-/GStreamer-CRITICAL-Meldung, kein reguläres STOP/DONE. EOF besagt nur, dass der Sender das Ende des Signaling-Streams vor STOP beobachtete; Ursache und Android-Empfang nicht aus Pi-Log bestimmbar. Abbruch vor Abschluss der 15-s-Messung, möglicher Android-Fehler in Medienstart, Medienmessung oder Netzwerk-/Lifecycle-Wächter, nicht nachgewiesen. Android-Fehlermeldung/Screenshot des dritten Laufs fehlt; ggf. unverändert wiederholen und beim nächsten Fehler App-Diagnose und zugehöriges Pi-Log sichern. Keine Änderung der Medienpipeline, Sicherheitsregeln oder ICE-Ownership-Korrektur auf Verdacht. Die vier gemeldeten erfolgreichen Läufe und der warnungsfreie Abbruch stützen die Cleanup-Korrektur; fünf vollständig erfolgreiche Wiederholungen nicht erreicht, vollständige A3b-Abnahme und separate Ressourcenprüfung offen. Keine Produktfreigabe.

12.12.2026 – weitere zehn unveränderte A3b-Wiederholungen nach dem einzelnen SIGNALING_EOF-Abbruch laut Nutzer sämtlich erfolgreich. Damit Wiederholung 10/10 bestanden, normale Läufe seit ICE-Ownership-Korrektur insgesamt 14/15 erfolgreich (93,3 %, nur deskriptive Stichprobe). Keine neuen Einzellogs/Screenshots vorgelegt; separate Werte, Hörbarkeit, Exitcodes und Warnungsfreiheit für diese zehn Läufe nicht unabhängig verifiziert. Erster warnungsfreier GDB-Abschluss sowie warnungsfreier dokumentierter Abbruch bleiben belegt. Sporadischer SIGNALING_EOF nach 2,587 s weiterhin ungeklärter Befund, nicht erneut gemeldet; keine spekulative Korrektur. Prototypfortsetzung mit A3c (Renderer und Medienfrische) empfohlen; D10b kodierte Nutzdaten/Zeitbasis als nächster Kinderclient-Schritt. Native Ressourcen-/Langzeitprüfung, Netzbindung, Negativtests, WSS-Regression und vollständige A3b-Abnahme weiterhin offen. Keine Produktfreigabe. PR #62 bleibt offen; vor diesem Dokumentationsnachtrag waren WebRTC lab CI, Python CI und License inventory/SBOM erfolgreich.
