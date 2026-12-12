# A3b – Wiederholungsstart des einmaligen Senders

Stand: 12.12.2026. Nur synthetischer Labortransport, keine Produktfreigabe.

## Gerätebefund

Nach dem ersten erfolgreichen Alpha-13-Lauf wurden laut Nutzer sieben weitere
Tests durchgeführt: zwei erfolgreich, fünf Abbrüche mit derselben Konsolenmeldung.
Damit insgesamt drei gemeldete erfolgreiche Läufe bei acht Versuchen, davon
sieben Wiederholungen. Nur für einen der fünf Abbrüche liegt ein Log vor;
keine einzelnen Zeiten oder Messwerte der übrigen Wiederholungen belegt.

`babycam-A3b.4xJJB9yW.log`, Start 22:09:02 CET:
Python 3.13.5, cryptography 43.0.0, GStreamer 1.26.2, Vorprüfung OK.
Danach ausschließlich `A3b fehlgeschlagen: OSError`, Runner Exit 1.
Warteanzeige/TCP_ACCEPT fehlen, folglich kein Nachweis einer Android-Verbindung,
TLS-Aushandlung oder Medienübertragung in diesem Versuch.
Die fünf Hashes im Log stimmen mit dem zuvor erfolgreichen Geräteprotokoll
rpweUjw6 überein (Logvergleich, kein unabhängiger Git-Bytevergleich).

## Ursache und Korrektur

Bisheriger A3b-Listener bindet die konfigurierte private IPv4 und den TCP-Port
ohne SO_REUSEADDR. Plausible Ursache: TIME_WAIT nach vorherigem aktivem
TCP-Verbindungsabbau. EADDRINUSE auf dem Pi noch nicht bestätigt; andere
Socket-/TLS-/Konfigurationsfehler sind anhand des bisherigen Logs nicht
ausgeschlossen. Ein lokaler Linux-Socket-Versuch außerhalb des Pi reproduzierte
EADDRINUSE ohne SO_REUSEADDR und erfolgreichen Wiederstart mit SO_REUSEADDR.
Ein zweiter aktiver Listener blieb mit EADDRINUSE gesperrt.

Korrektur: SO_REUSEADDR vor bind, kein SO_REUSEPORT. Phasen CONFIG,
TLS_CONTEXT, TCP_SOCKET, TCP_REUSEADDR, TCP_BIND, TCP_LISTEN ergänzen.
Feste errno-Codes statt fremder Fehlertexte; TLS-Diagnose unverändert.
Keine automatische Portänderung, kein Beenden anderer Prozesse, keine
Änderung an mTLS, Client-IP/Pins, SDP/ICE, Medienpfaden, Fristen oder PKI.
Kanonischer Sender und bytegleicher child-client-Spiegel gemeinsam aktualisiert.
Regression: schneller TCP-Wiederstart nach aktivem Close, Sperre eines
zweiten Listeners, redigierte errno-Zuordnung. Kein Android-Update.

## Nächster Gerätetest

Nach Merge auf PC main aktualisieren und nur child-client synchronisieren.
Bereits bestehende TIME_WAIT-Verbindungen des alten Senders können den ersten
Start des neuen Senders noch blockieren; ggf. ablaufen lassen. Mit ss den
konfigurierten Port auf LISTEN und TIME-WAIT prüfen, keine Prozesse blind beenden.
Zehn unmittelbar aufeinanderfolgende vollständige A3b-Läufe mit unveränderter
Alpha 13, Screenshot/Log/Hörbarkeit und Fehlerphase je Lauf erfassen.
Ziel: zehn erfolgreiche Starts, kein TCP_BIND-Fehler, Medienprüfung und
regulären Abschluss getrennt bewerten. Bei erneutem Fehler feste Phase/errno
auswerten statt Port oder Sicherheitsregeln ändern.

Die native gst_object_unref-Warnung beim erfolgreichen Abschluss ist ein
separater offener Befund; diese Änderung korrigiert ihn nicht. ICE-Retry,
Netzpfad-/Negativtests, WSS-Regression, Ressourcenprüfung und vollständige
A3b-Abnahme bleiben offen. A3c/D10b noch nicht umgesetzt.

## CI-Nachtrag (12.12.2026)

Push-Lauf 49026946089 und PR-Lauf 49026967603: nativer D10a-Loopback und Trixie bestanden, A3b-mTLS-Integration jeweils `RuntimeError: Sender nicht bereit` unmittelbar vor dem Client-Verbindungsaufbau. Simulator-, Python-, Android- und Lizenz-CI bestanden. Ursache im Testcode: erste stdout-Zeile muss bislang die Warteanzeige enthalten; neue CONFIG-/TCP-Phasen stehen davor. Test wartet nun auf die exakte vollständige Warteanzeige innerhalb von 15 s und 16 KiB Startlog (binärer Pipe, absolute Frist auch bei Teilzeilen); EOF/Frist/Limit bleiben Fehler. Konsumierte Startdiagnose bleibt im CI-Log. Drei Regressionstests für Phasen vor READY, EOF/Fehlermeldung statt READY und Teilzeilenfrist. Keine Änderung der Senderimplementierung, keine Lockerung von mTLS, Medienprüfung oder Cleanup-Anforderungen. Neuer CI-Lauf noch nicht bestätigt; Pi-Wiederholung weiterhin offen.

12.12.2026 – PR #58 nach main gemergt (f8d2794, main 3b8aad4): Nutzer meldet zehn unmittelbar aufeinanderfolgende erfolgreiche A3b-Tests, jedoch GStreamer-CRITICAL bei allen zehn. Letztes Log babycam-A3b.p921O7VH.log: sämtliche TCP-/TLS-/ICE-Phasen, STOP/DONE, Exit 0; 16,455 s CONNECTED, 416 Video-Rohbuffer (25,28/s), 778 Audio-Rohbuffer (47,28/s), RTP-Buffer-/List-Ereignisse 484/829 (29,41/50,38/s). GStreamer-CRITICAL gst_object_unref ref_count > 0 nach Sender-Cleanup-Bestätigung. Neun weitere Läufe nur durch Nutzerbericht belegt; Einzelmesswerte und Hörbarkeit nicht separat protokolliert. TCP-Wiederstart und wiederholbarer Medienlauf in dieser Serie bestanden; ursprüngliches errno auf Pi nicht nachgewiesen. Native Ressourcenfreigabe weiterhin nicht bestanden, A3b-Gesamtabnahme offen. Nächster Schritt: ein separater Cleanup-Diagnoselauf (Runner-Modus cleanup, GDB, G_DEBUG=fatal-criticals), siehe ANDROID_A3B_RESTART.md. Keine Änderung der Medienpipeline oder Android-App, keine Produktfreigabe.

## Native Cleanup-Diagnose

Letzter Lauf startete 22:25:15 CET, Critical 22:25:42.226 CET; Python 3.13.5,
cryptography 43.0.0, GStreamer 1.26.2. Protokollierte SHA256:
webrtc_lab.py 4c5430be3e72d97ac5a289c24b016d2604ac386ca19e25c75f4e90fabd7e143f,
webrtc_sender.py a42dc299dcf982273c08fb3f93e410186c246e1ad1c1e017b583ceed1a45ff8a.
Gerätehashes nicht unabhängig gegen Git verifiziert. Konkrete native
Objekt-/Ownership-Ursache offen. Keine spekulativen unref-/GC-Änderungen,
keine Warnungsunterdrückung.

Der normale Runner-Modus run bleibt unverändert. Neuer optionaler Modus
cleanup führt dieselbe Vorprüfung und den gleichen einmaligen synthetischen
Sender unter lokalem GDB aus. G_DEBUG=fatal-criticals nur im Debuggee,
kein globaler Systemwechsel. GDB stoppt beim ersten fatalen Critical
und gibt bis zu 40 Stackframes ohne Argumentwerte aus. Kein Weiterlaufen
nach dem Fehler, keine Core-/Speicherabbilder angefordert, Core-Limit 0,
kein automatischer Skript-/Debuginfod-Download, kein root für Test.
GDB muss vorhanden sein; falls nicht, manuell über Paketverwaltung installieren.
Diagnose kann lokale Adressen, Pfade, Bibliotheks- und Symbolnamen enthalten;
vor Weitergabe prüfen. Keine PKI-/SDP-/Speicherexports. Keine Aussage über
vollständige Symbolisierung ohne passende Debugsymbole.

```bash
bash scripts/test_android_a3b.sh cleanup "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP"
```

Android Alpha 13 unverändert, nach Warteanzeige A3b starten.
Ein absichtlicher Abbruch im Debugger und ein von null verschiedener
Diagnose-Exitcode sind bei reproduziertem Critical zu erwarten, auch
wenn Android den vorherigen DONE-Abschluss schon erfolgreich verarbeitet
hat. Das ist kein neuer Medienfehler. Bei normalem Prozessende kann
GDB "No stack" melden; kein Nachweis der Warnungsfreiheit über mehrere
Läufe. Ein vollständiges neues Log zur Analyse genügt zunächst.
Debugger kann zeitliches Verhalten beeinflussen; bei nicht reproduziertem
Critical gesondert untersuchen. Nach Stacktrace gezielte Ownership-
Korrektur, anschließend erneut normale A3b-Regression und native
Warnungsfreiheit prüfen. Keine App-/PKI-Änderung, keine Produktfreigabe.
