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
