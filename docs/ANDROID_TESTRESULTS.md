# Android – manuelle Testergebnisse

## Testlauf 01 – 03.12.2026

- App: 0.1.0-alpha.1, [GitHub-Prerelease](https://github.com/mmue90/better-baby-cam/releases/tag/android-v0.1.0-alpha.1).
- Quelle: Rückmeldung des Nutzers, keine unabhängige Messung.
- Aufbau: reales Android-Smartphone, lokale In-Process-Simulation zweier Kinderclients. Gerät: Google Pixel 9a; Betriebssystem: GrapheneOS, laut Nutzer zum Testzeitpunkt neueste Version. Exakte GrapheneOS-Buildnummer und Android-Basisversion nicht angegeben; ebenso genaue Testzeit, Alarmzeitmessungen, Wiederholungszahl und Logs.
- CI: [Android](https://github.com/mmue90/better-baby-cam/actions/runs/47028860021) und [Python](https://github.com/mmue90/better-baby-cam/actions/runs/47028859909) erfolgreich, Release veröffentlicht. Node.js-20-/setup-java-v4-Warnungen: Actions im Wartungsbranch aktualisiert; erneuter CI-Nachweis offen.

| Manueller Teiltest | Ergebnis laut Nutzer |
|---|---|
| Benachrichtigung bei gesperrtem Display | Bestanden |
| Akustischer Alarm bei gesperrtem Display | Bestanden |
| Vibrationsalarm | Offen |
| Verbindungswarnung | Bestanden |
| Verbindungsalarm | Bestanden |
| Wiederverbindung | Bestanden |
| ACK-Ausfall | Bestanden |
| Sensorfehler | Bestanden |
| Mehrkameraüberwachung | Bestanden |
| Hintergrundbetrieb über 30 Minuten | Offen |
| Energiesparmodus | Bestanden |
| Beenden des Testdienstes | Bestanden |

Bilanz: 10 bestanden, 0 gemeldete Fehler, 2 offen. Die Aussagen bestätigen qualitative Teilfunktionen, keine gemessenen 4-/6-s-Grenzwerte. Keine echte WLAN-Verbindung, Medien, Authentifizierung oder OS-/OEM-Matrix getestet. Doze nicht allein durch Energiesparmodus nachgewiesen. Keine vollständige Abnahme eines Systemtestfalls oder Freigabe zur Überwachung eines Kindes.

## Nacharbeit

Vibration und mindestens 30 Minuten Hintergrundbetrieb prüfen; exakte GrapheneOS-Buildnummer, Android-Basisversion und Messprotokoll ergänzen. Für den Langzeittest nach 30 Minuten bei gesperrtem Display einen verzögerten simulierten Ausfall auslösen (dafür kurz entsperren und erneut sperren; dies ist kein Nachweis eines ununterbrochenen Doze-Tests). Alternativ vor dem Sperren einen verzögerten Ausfall auslösen und den Alarm nach längerer Sperrzeit kontrollieren; das misst nicht einen erst nach 30 Minuten auftretenden Ausfall. Für reproduzierbare Langzeittests eine frei wählbare Ausfallverzögerung in späterer Laborversion vorsehen. Keine Daueralarmierung unbeaufsichtigt.

## Zuordnung nach ID-Migration

T37: Verbindungswarnung, Verbindungsalarm, ACK-Ausfall und Wiederverbindung qualitativ bestanden; keine exakten Zeitmessungen. T38: Benachrichtigung und Ton bei gesperrtem Display, Energiesparmodus qualitativ bestanden; 30-min-Test, Doze-Messung und weitere Geräte offen. T28: Mehrkamera-Simulation bestanden. T34: simulierter Sensorfehler bestanden. T30: Ton bestätigt, Vibration und weitere Audio-/Berechtigungsfälle offen. T36: Release/Installation bestätigt, unabhängige Prüfsummen-/Updateprüfung offen. Stop des Dienstes bestanden; kein Nachweis für Prozesskill/Force-stop (T23).

## Nachmeldung – Vibrationsalarm

Der Nutzer meldet, dass bei einem Alarm aktuell keine Vibration wahrnehmbar ist (Pixel 9a/GrapheneOS; genauer Build und Betriebszustand nicht angegeben). Der ursprüngliche Alpha-1-Testlauf bleibt unverändert. T30/T38/T43: Vibrationsfunktion derzeit negativ gemeldet; Korrektur im Aufgabenbranch, Wiederholungstest offen. Keine bestätigte Ursache allein aus der Codeprüfung.

### Erneute Nachmeldung – Alarmvibration weiterhin ohne Ausgabe

Nutzer meldet auch nach der ersten Korrektur (Alarmattribute am Standardvibrator) weiterhin fehlende Vibration. Direkter Manager-Aufruf ab API 33 als nächster Diagnoseversuch; kein bestätigter Fix. Exakte APK-/OS-Buildnummer und Systemdiagnose fehlen. T30/T38/T43 bleiben offen bzw. negativ gemeldet; erneuter Gerätetest erforderlich.

### Weitere Nachmeldung – direkter VibratorManager ohne spürbare Ausgabe

Nutzer meldet auch nach dem direkten Manager-Aufruf weiterhin keine Vibration. Ursache nicht bestätigt. Keine weitere Vibrationsänderung in diesem Akkufunktionsschritt; Android-Systemdiagnose nach Testalarm (adb shell dumpsys vibrator_manager), konkrete OS-/APK-Buildnummer und Einstellungen fehlen. T30/T38/T43 bleiben offen bzw. negativ gemeldet. Auch neue Akkuwarnungen können auf diesem Gerät derzeit nicht als tatsächlich vibrierend bestätigt werden.

## Rückmeldung 04.12.2026 – Ausgangslage für Abschnitte 4/5

- Nutzer hat am Pixel 9a mit GrapheneOS bestätigt: Weckervibration war in den Systemeinstellungen deaktiviert. Nach Aktivierung vibrierte das Gerät beim Testalarm. Damit ist der bisherige USAGE_ALARM-Pfad in diesem konkreten Test nachgewiesen; keine Aussage zu gesperrtem Display, WSS-Ausfall oder der neuen Benachrichtigungskategorie. Neue Standardkategorie NOTIFICATION ist eine nachfolgende Implementierungsentscheidung und muss erneut getestet werden. Kein OS-Bug nachgewiesen.
- Im separaten Simulator-Testchat wurden am 03.12. gelegentliche kurze HB-/ACK-Timeouts berichtet. Historische Meldung zu M08/M09 (fehlende App-Akkuwarnung) und Ladeanzeige führte zur Implementierung im PR #17. Server-Negativtests M34–M36 wurden später anhand der TLS-/HTTP-Clientausgaben geprüft; sie sind keine Android-Negativtests. Andere M-Testnummern nicht ohne zugehörigen Simulator-Testplan als Android-Abnahme übernehmen.
- Die vorherige Android-Checkliste zeigt vorläufige positive Markierungen für Akku 20/10 %/unbekannt, Lade-/Stromzustände und Ende der Akkuwarnung; Netzwerkrecht, VPN, zwei Server, unabhängiger Ausfall und Serverneustart; Identität nach Neustart, IP-Persistenz/Änderung. Diese Markierungen wurden nicht als vollständiges Messprotokoll übermittelt; bitte als Teilhinweise, nicht als Abnahme des neuen Builds betrachten.
- PR #17 wurde nach main gemergt; CI für dessen letzten Commit d445eb3 erfolgreich. Abschnitt 4/5 bringt geänderte Ausgabe, Discovery, UI und Diagnose, daher Regression erforderlich. Exakte APK-/OS-Buildnummer, gemessene Zeiten und Export fehlen noch. Reale Testdurchführung durch Nutzer; kein Einsatz am Kind.

## Obtainium / Folgestufe (09.12.2026)

Nutzer meldete erfolgreiche Installation über Obtainium; in der zuletzt sichtbaren Testcheckliste waren K01 (Installation) und K02 (Update signierter Alpha 1 auf Alpha 2 ohne Deinstallation) als bestanden markiert. Qualitative Teilnachweise, kein vollständiger Messbericht oder unabhängig verifizierter Signatur-/Versions-/Persistenznachweis. GitHub-Prerelease android-v0.1.0-alpha.2 ist vorhanden. T36 bleibt für Folgeupdate mit Erhalt der Laboridentität/Einstellungen offen; übrige Geräteprüfungen aus Abschnitt 5 nicht als bestanden angenommen.

## A3a – native WebRTC-Empfängerprüfung (Rückmeldung 10.12.2026)

- Quelle: Nutzer-Screenshot der laufenden App, bei gestoppter Simulation. Gerät laut bisherigem Testkontext Pixel 9a/GrapheneOS; exakter OS-Build und ABI nicht im Screenshot belegt.
- Angezeigte Build-Revision `eb28cf7403f7` stimmt mit dem Merge-Commit `eb28cf7403f7d740d4f730905c2fbfced6cec3ab` von PR #40 überein. GitHub-Prerelease android-v0.1.0-alpha.3 vorhanden; die Versionsanzeige selbst ist im Screenshot nicht sichtbar.
- Angezeigtes Ergebnis: „Empfänger-Offer erstellt: H.264 und Opus, nur Empfang. Kein Netzwerk-/Dekodiertest.“
- Bewertung: A3a lokale native Empfängerprobe auf dem gemeldeten Gerät bestanden. Native Initialisierung, EGL/Decoder-Factory, PeerConnection, recvonly-Audio-/Video-Transceiver, SDP-Offer und implementierte SDP-Prüfung mit beiden Codecs erfolgreich laut App-Ausgabe. Kein separater Nachweis einzelner nativer Operationen durch Instrumentierung.
- Offen: Wiederholung und nachfolgender WSS-Regressionstest, Paketmitschnitt/Netzruhe, tatsächlicher H.264-/Opus-Decode und Hardwarebeschleunigung, Audioausgabe, ICE/DTLS-SRTP und authentifiziertes D10a-Signaling, native WLAN-Routenbindung, Ressourcen-/Gerätematrix und produktive Medienfreigabe. Keine vollständige T27-/Sicherheitsabnahme. A3b inzwischen implementiert und gemergt (PR #44); Android/Pi-Geräteprüfung offen, siehe ANDROID_A3B_MEDIA_LAB.md. Kein Einsatz am Kind.

## T36/T39/T44 – Identität nach Update (10.12.2026)

Nutzer meldet: importierte Zertifikate nach App-Update nicht beibehalten. Negativer qualitativer Befund; genaue Versionskombination, Build, Profil, Installer-Verhalten und Wortlaut der Identitätsanzeige nicht belegt. Alpha 2–4 Speichervertrag unverändert; Erststartdialog ohne Altbestandsprüfung identifiziert, tatsächlicher Verlust nicht reproduziert. Alpha 5: differenzierte Diagnose und Altbestandsprüfung, automatisierter Emulator-Update-Regressionstest ergänzt. Reale Wiederholungsprüfung über Obtainium offen. Bereits verlorenes Material kann ohne Originaldateien/Keystore nicht rekonstruiert werden. Kein Produktfreigabenachweis.

### CI-Startfehler beim Update-Test

PR #45, Android identity update regression, Run 48527522780: alte und neue APK einschließlich Test-APK erfolgreich gebaut; Emulatorstart nach 240 s mit Exit 124 und anschließend `no emulator detected` abgebrochen. Keine Instrumentierungsphase erreicht. Konkrete Emulatorursache nicht feststellbar, da Startlog nicht ausgegeben wurde. Korrektur: ADB vor Start, fester gerader Port, KVM-Prüfung, aktuelle Software-GPU-Option ohne Vulkan, begrenzte 600-s-Bootfrist mit Prozess-/Paketmanagerprüfung und Startlog bei Fehler. Keine Lockerung der eigentlichen Update-/Integritätsprüfungen. Erneuter CI-Nachweis offen.

Folgeläufe 48529415718 (PR) und 48529401305 (Push): beide APKs erneut erfolgreich gebaut. Runner `ubuntu-latest` ist Ubuntu 26.04.1, Emulator-QEMU scheitert bereits bei `-version` mit fehlender `libpulse.so.0` und Exit 127. Damit ist die konkrete Ursache dieser Läufe ein fehlendes Host-Paket, nicht die App- oder Keystore-Prüfung. Korrektur: ausschließlich den Emulator-Workflow auf `ubuntu-24.04` festlegen, PulseAudio-/ALSA-, NSS-, Grafik-/X11-Laufzeitbibliotheken explizit installieren, KVM-/Launcher-Vorprüfung vor die APK-Builds verschieben und bei Loaderfehler `ldd` ausgeben. Keine Änderung der App-Version, der Sicherheitsprüfungen, des Testablaufs oder des Release-Workflows. Erneuter CI-Nachweis und Smartphone-Update offen.

Folgeläufe 48530440433 (PR) und 48530429522 (Push): Ubuntu 24.04, Installation der Host-Bibliotheken, Emulator 37.3.10.0, KVM (Version 12) und beide APK-Builds erfolgreich. Neuer Fehler `Unknown AVD name [babycam-update]` / fehlende `babycam-update.ini`; avdmanager meldet außerdem SDK-XML-Versionswarnungen. Konkrete Ursache der fehlenden Indexdatei (Erzeugung oder abweichender Suchpfad) noch nicht nachgewiesen. Korrektur: gemeinsames explizites ANDROID_SDK_HOME/ANDROID_USER_HOME/ANDROID_AVD_HOME im Runner-Temp-Verzeichnis, expliziter AVD-Datenpfad per avdmanager, Prüfung der Index-/Konfigurationsdateien und des von Emulator erkannten Namens vor dem APK-Build, zusätzliche Diagnose der AVD-Liste. Keine Änderung des Update-/Keystore-Tests. Neuer CI-Nachweis offen.

### Erfolgreicher CI- und Gerätebefund (10.12.2026)

- CI: PR #45, Commit `4afee35c374d0f449ce46e36ca6978ec13aebd8a`, [PR-Lauf 48531913325](https://github.com/mmue90/better-baby-cam/actions/runs/48531913325), Job 149101199257. Host-Vorprüfung, AVD-Erstellung/-Erkennung, Emulatorstart und vollständiger Update-Test erfolgreich. Instrumentierungsprotokoll: `seed_ok`, `verify_ok`, erneut `verify_ok` nach Prozessneustart, `faults_ok`, jeweils Result-Code -1 (RESULT_OK). Auch Push-Lauf 48531901587 erfolgreich. Damit im API-35-Emulator der Erhalt von verschlüsselter Identitätsdatei, passendem Schlüssel (Schlüsselbesitzprüfung), Client/CA/Manifest, Serveradressen und Rasteroption über das Update Alpha 4 → Alpha 5 nachgewiesen; fehlende/manipulierte Datei ohne automatische Löschung, Wiederherstellung und explizite Löschung ebenfalls geprüft. Temporäre Test-PKI und Debugsignatur, kein Produktionsschlüssel.
- PR #45 gemergt; GitHub-Prerelease android-v0.1.0-alpha.5 am 10.12.2026 veröffentlicht. Nutzer meldet am selben Tag: „Die neue Version hat die gespeicherte Laboridentität behalten“. Positiver qualitativer Gerätebefund für den Erhalt der Identität beim Update auf die neue Version (T36, Teilnachweis T39/T44). Kontext: Alpha 5 und bisherige Obtainium-Installation, Pixel 9a/GrapheneOS; exakter installierter Build, Ausgangsversion und OS-Build sowie separate Fingerprint-/Schlüsselbesitzprüfung am Gerät nicht mitgemeldet.
- Offen: Erhalt der Serveradressen und übrigen Einstellungen auf dem Smartphone, erneuter WSS-mTLS-Verbindungsaufbau, Prozess-/Telefonneustart auf dem Smartphone, weitere Geräteprofile und vollständige T36/T39/T44-Abnahme. Ursprüngliche Verlustursache weiterhin nicht eindeutig nachgewiesen. Keine Produktfreigabe.

10.12.2026: Nutzer bestätigt erfolgreichen Import nach OpenSSL-Neuverpackung der Pi-PKI (PR #49), anschließend A3b „Vorbereitung fehlgeschlagen (IllegalStateException)“. Kein TCP-/mTLS-/Mediennachweis aus dieser Meldung. Vorbereitung umfasst WLAN-Auswahl, direkte Route, Isolationsprüfung inklusive Android-Standardnetz, Identität, TLS-Kontext und Socket. Fehlendes Standardnetz bei verbundenem Offline-WLAN ist plausible, nicht bestätigte Ursache. Alpha 6 ergänzt feste Fehlercodes je Vorbereitungsschritt und Isolationsgrund, auch bei später erkanntem Netzwechsel; keine IP-Adressen/SDP/Schlüssel/Rohfehler. Bestehende Zulassungsbedingungen unverändert (WLAN muss Standardnetz sein, kein konkurrierendes Mobilfunk/VPN/Ethernet/Internet-Netz, unbekannte konkurrierende Capabilities ablehnen). Keine Lockerung, kein process binding, kein produktiver Netzwerkmodus. JVM-Tests der unveränderten Isolationsentscheidung und redigierten Fehlercodes. A3b Geräteprüfung weiterhin offen. Änderungen im laufenden Diagnose-PR #49, erneute CI erforderlich.

10.12.2026: Nutzer meldet Alpha 6 A3b-Vorbereitung [WIFI_SELECTION], kein VPN aktiv. Fehler entsteht in gemeinsamer WLAN-Auswahl vor Route/TLS; Ursache auf Gerät offen. Bisher exakt ein WIFI/NOT_VPN-Kandidat aus getAllNetworks nötig. Alpha 7 bevorzugt direkt gemeldetes Standard-WLAN mit bestätigten Capabilities, unabhängig von separater Enumeration; wenn Standardnetz nicht WLAN, nur eindeutiger zulässiger Kandidat. Aktives VPN, unbekannte Standardnetz-Capabilities, fehlende Berechtigung und mehrdeutige Auswahl weiterhin ablehnen; kein Default-Socket-Fallback. A3b-Meldungen WIFI_PERMISSION/WIFI_NONE/WIFI_MULTIPLE/WIFI_CAPABILITIES/VPN unterscheiden. GrapheneOS kann bei gesperrter Netzwerkberechtigung Netzwerk als nicht verfügbar melden; WIFI_NONE beweist keine konkrete Berechtigungsursache. Unveränderte direkte Routen-, Socket-, konkurrierende Netz-, SDP-/RTCStats- und TLS-Prüfung; normales Heim-WLAN weiterhin unterstützt, kein separates Netz. Shared NetworkSelector betrifft auch WSS und Discovery, Regression erforderlich. Reine Kotlin-Auswahltests einschließlich Standard-WLAN trotz mehrerer Kandidaten und fail-closed Fälle. Keine PKI-/Pi-Änderung. CI und Geräteprüfung offen; kein Release.

10.12.2026 – A3b Gerätebefund babycam-A3b.Yld55A0V.log: aktualisierte Senderdiagnose vorhanden, direkte Route und Client-IP, mTLS/ALPN/Client-Pin, Pipeline/ICE_BIND, OFFER und Eintritt in ANSWER bestätigt. Android Alpha 6 meldet SDP-Answer (IllegalArgumentException); Pi ANSWER: LabError, Exit 1. Kein Nachweis einer empfangenen/validierten Answer oder ICE/DTLS-Medienverbindung. Zusätzlich nach CLEANUP zwei GLib-GObject-CRITICAL (g_object_set_qdata_full/g_object_unref, G_IS_OBJECT), auch vorheriger Lauf mit gst_object_unref ref_count. Native Lebensdauer-/Cleanup-Ursache offen, nicht als sauberer Abschluss werten; separat beim nächsten Senderlauf beobachten. Nutzer bestätigte frühere WIFI_SELECTION-Ursache: GrapheneOS-Netzwerkberechtigung ausgeschaltet, inzwischen freigegeben. Keine neue PKI erforderlich. Alpha 7 (PR #50) ergänzt genaue Android-Phasen von Remote-Offer über Track/Sdp-Answer, ICE-Gathering, Answer-Prüfung bis Versand und feste SDP-Ablehnungscodes ohne IPs, SDP, ICE-Credentials oder Fingerprints. Bestehende Zulassungsbedingungen unverändert; insbesondere mDNS/IPv6/fremde Kandidaten weiterhin ablehnen, kein STUN/TURN, kein unsicheres Signaling. JVM-Regression für konkrete Ablehnungsgründe. Kein bestätigter Fix der eigentlichen Ursache; erneut auf Smartphone testen. Keine Produktfreigabe.
