# Entwicklungsplanung

Keine Termine festgelegt. Alle Phasen offen.

1.  Hardwarevalidierung: Pi, Kamera, I²S, UPS-Revision, mechanische Passprobe der beschlossenen Direktmontage (T20), Strommessung und GPIO. Gate: bestandene Passprobe, stabile Versorgung und Sensorzugriffe.
2.  Lokale Erkennung: Dualstream, Bewegung, VOX, IR-Steuerung zunächst ohne Einsatz am Kind. Gate: reproduzierbare Ereignisse.
3.  Medien: H.264/Opus/WebRTC im isolierten Testnetz, Zeitstempel und Latenz. Gate: Full-HD stabil, keine Medien im Leerlauf.
4.  Sicherheit und Netz: Pairing, Authentifizierung, mDNS, Direkt-AP, Relay. Gate: negative Sicherheitstests und Offlinebetrieb.
5.  Zuverlässigkeit: Heartbeats, Watchdogs, Akkustatus, Fehlerbehandlung. Gate: Ausfalltests bestanden.
6.  Elternclient und App: Hardwareauswahl, Mehrkamera, Alarmierung, Android; iOS separat.
7.  Integration: Laufzeit, 72-h-Dauerlauf, thermische/elektrische/photobiologische Prüfung. Gate: dokumentierte Abnahme; bis dahin Laborprototyp.

Abhängigkeiten: Stromversorgung vor Akkutests; Protokoll und Rollen vor produktiver App; IR-Sicherheitsbewertung vor Einsatz am Kind.
