# Android Alpha 2 – Integrations- und Geräteprüfung

Stand 04.12.2026, Abschnitt 5. Ziel: Entwicklungs-Gate vor produktivem Pairing/WebRTC, keine Freigabe zur Überwachung eines Kindes. Alle hier beschriebenen neuen Geräteprüfungen offen bis dokumentierter Ausführung. Historische Nutzerergebnisse in ANDROID_TESTRESULTS.md, normative IDs in ANDROID_TESTPLAN.md.

## Aufbau und Identifikation

- Pixel 9a mit GrapheneOS; exakten OS-Build, Android-API, APK-Version und angezeigte CI-Revision notieren. Signierte Alpha-2-Labor-APK nach Nutzerfreigabe und manuellem Release auf main verwenden; alternativ temporäre CI-Debug-APK. Obtainium-Konfiguration siehe ANDROID_RELEASE.md; keine Hintergrundinstallation, Überwachung vorher stoppen. .debug und Release sind getrennte Apps; PKI ggf. neu importieren.
- Zwei Python-Simulatoren mit individuellen provisionierten IDs/Pins/Ports, WLAN und Netzwerkberechtigung. Anleitung simulator/README.md und simulator/windows/README.md. Kein Einsatz am Kind. Testton/Vibration in beaufsichtigter Umgebung.
- Erster Test mit Benachrichtigungskategorie, Benachrichtigungston und -vibration aktiv, Weckervibration aus; zweiter Test mit Alarm/Wecker. Einstellungen und DND notieren. ToneGenerator nutzt jeweiligen Stream, Kanal ist für Doppeltonvermeidung stumm; keine pauschale Garantie für OS-Audio/Vibration.
- Pro Fall Soll/Ist, Ergebnis (bestanden/fehlgeschlagen/offen), Testlaufzeit, Export und ggf. anonymisierten Paketmitschnitt erfassen. App-Protokoll verwendet monotone Zeit seit Teststart. Alarmzeit zusätzlich vom letzten gültigen Fortschritt messen, nicht nur vom Serverbefehl. Warnziel 4 s, Alarmziel 6 s, Tick 250 ms; reale Abweichungen notieren, keine pauschale Abnahme bei Überschreitung.

## Testblöcke

| Block / IDs | Durchführung | Soll |
|---|---|---|
| A T30/T38/T43 | Testalarm an, Display aus, realer WSS-Ausfall; beide Kategorien; DND, stumme Benachrichtigung, Headset/Anruf | Ton, Vibration, Benachrichtigung getrennt erfassen; richtige Systemeinstellung; keine garantierte Ausgabe bei OS-Sperre |
| B T40/T35 | Suche mit zwei provisionierten und einem nicht provisionierten Simulator, gleiche IP/verschiedene Ports, falsches TXT/Port, konkurrierende Adresse; Abbrechen/Netzwechsel | Nur eindeutige passende Adresshinweise, keine automatische Zulassung, manuelle Eingabe weiterhin möglich |
| C T39/T44 | tatsächliche PKI, falsche Pins/CA/abgelaufen, Widerruf, Neustart, Löschung; IP ändern/leeren/speichern | mTLS vor Daten, Authfehler blockiert, keine alten Daten oder falsches OK |
| D T37/T41/T42/T28 | zwei WSS-Server, no-ack/mute/disconnect/normal, Neustart, busy; zweiter Server bleibt verbunden | unabhängige HB/ACK, gemessene Warn-/Alarmzeit, frische Sitzung/Status vor OK |
| E T29/T44 | battery 20/10/unknown/80, power battery/external/charging/unknown, Disconnect, Warnung bei gesperrtem Display | richtige Warnstufe, alte Werte verschwinden, getrennte Strom-/Ladeanzeige, Linkalarm vorrangig |
| F T40/T33 | WLAN ohne Internet/Mobilfunk parallel, WLAN aus/ein, VPN, GrapheneOS-Netzrecht entziehen, fremde Route; Paketmitschnitt | kein Ausweichen auf DNS/Proxy/Mobilfunk; Discovery erneut manuell bei Netzwechsel |
| G T38/T43 | nach 30 min Display-Sperre gezielter Serverausfall, Doze natürlich/erzwungen getrennt; Energiesparen | Alarm im vorgesehenen Betriebsprofil, Zeitmessung und Einschränkungen dokumentiert |
| H T23/T33 | Rotation, UI-Neustart, Recents-Wischen, Task-Manager-Stop, Force-stop, Telefonneustart | keine doppelten Sitzungen, keine falsche Überwachung, Server bemerkt fehlenden ACK; kein Alarmversprechen nach Prozesskill |
| I T32 | 8 h zwei Simulatoren, Display gesperrt, CPU-Zeit/RAM/Telefonakku/Temperatur, geplante Störung am Ende; bei Alarm eingreifen | stabile Zustände, keine unaufgeklärten Timeouts; tatsächliche Ressourcen und Alarmzeiten protokolliert |
| J T31/T44 | Export während und nach Stop, App-Backup/Logs/Assets prüfen, Dateiauswahl abbrechen | keine Adressen/UUIDs/Schlüssel/Medien, Protokoll begrenzt, kein automatischer Upload |
| K T36 | nach Release: SHA-256 und APK-Signatur, Update mit gleicher Signatur und erhöhtem versionCode | Installation/Update und Einstellungen erhalten, keine Geheimnisse in Release |

### Langzeitlauf

Beispiel aus Simulator-Verzeichnis, Docker-Projekt babycam1:

```sh
docker compose -p babycam1 exec simulator python -m lab.ctl after 1800 disconnect
```

Vor Sperren starten, nicht zwischendurch entsperren. Für 8 h entsprechend `after 28800 disconnect`, Testende beaufsichtigen. Bei Bedarf `cancel` und `normal` über lokale Konsole. App-Protokoll vor Prozessende oder neuem Test über **Diagnoseprotokoll exportieren** sichern; nach normalem Stop möglich. Kein unbeaufsichtigter Daueralarm. Für OS-Doze/Prozessdiagnose bei Bedarf lokal `adb shell dumpsys deviceidle`, `adb shell dumpsys vibrator_manager`, `adb shell dumpsys meminfo io.github.mmue90.betterbabycam.prototype.debug` verwenden; keine vollständigen unredigierten Dumps veröffentlichen. Erzwungener Doze separat vom natürlichen Test erfassen; ADB/USB-Laden kann Betriebsbedingungen verändern. Native Heap und CPU-Zeit im Export sind Stichproben, keine Gesamt-RAM-/CPU-Auslastungsmessung. Export auf Lücken/verworfene Einträge prüfen.

## Ergebnisvorlage

| Feld | Ist |
|---|---|
| Datum / Testblock | |
| APK-Version / CI-Revision | |
| Android-/GrapheneOS-Build | |
| WLAN / Simulatoranzahl / Netzrechte (ohne Geheimnisse) | |
| Ausgabe-Kategorie / Lautstärke / Vibration / DND | |
| Laufzeit / Display / Energiesparen / Doze | |
| HB-/ACK-Alter bei Warnung und Alarm | |
| Ton / Vibration / Benachrichtigung | |
| Telefonakku Start/Ende, RAM/CPU/Temperatur | |
| Ergebnis / Abweichung / Export-Datei | |

## Entwicklungs-Gate (Vorschlag, keine Produktabnahme)

CI am aktuellen Commit erfolgreich; A–J mit Schwerpunkt A–G und 8-h-Laborlauf dokumentiert; sporadische HB-/ACK-Aussetzer erklärt und beherrscht, keine falsche Bereitschaft oder unerlaubte Route. Unbeherrschbare OS-Einschränkungen dokumentieren. K beim signierten Alpha-2-Labor-Prerelease beginnen (Erhalt der Alpha-2-PKI erst beim nächsten signierten Update). Vollständige Gerätematrix, 72-h-Lauf, reale Medien und produktive Sicherheit bleiben gesonderte Produktabnahme. Abschnitt 6/Release nicht automatisch durch diesen PR.

## Ergänzung 06.12.2026: gezielte Diagnose und Discovery-Regression

- B: WLAN-Suche mit beiden provisionierten Simulatoren, bei ausstehender/fehlgeschlagener Auflösung oder 24-Dienstgrenze (mehr als 24 Namen) keine Teilfundstellen übernehmen; erneute Suche oder manuelle Eingabe. WLAN nach Suchende, vor Übernahme wechseln; alte Routenhinweise ablehnen. mTLS weiterhin unabhängig verpflichtend.
- D/G/I: Diagnoseexport nach spontanem HB-/ACK-Timeout auswerten. Je Kamera Versuchs-/Abbruchzähler, letzte technische Fehlerkategorie und Close-Code, HB-/ACK-Alter, Zeitgeberlücken erfassen. Close-Code ist lokaler Abbruchcode/Transportmeldung, kein garantierter Nachweis der physischen Ursache. Keine Alarmfristen lockern. Bei frischen HB/ACK und ausbleibendem Status >=30 s muss Akkustatus unbekannt sein, neue korrelierte Anfrage erforderlich.
- K: Obtainium zunächst mit existierender signierter Alpha 1 verbinden. Nach Veröffentlichung Alpha 2 Versionswechsel und Installation ohne Deinstallation prüfen. Neue Laboridentität importieren, IPs/Alarmkategorie konfigurieren und bei nächstem signierten Update prüfen. Keine Geheimnisse im Obtainium-Export. Alle realen Tests offen bis Rückmeldung.
