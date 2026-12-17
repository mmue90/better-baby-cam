# P09 / T19 – Physische Ende-zu-Ende-Latenz und AV-Synchronität

Stand 15.12.2026. Vorbereitung, noch keine Messwerte. Referenz: [Alpha 28](CHILD_WEBRTC_ALPHA28_RESULTS.md). T19-Ziele aus [TESTPLAN.md](TESTPLAN.md): Video <500 ms, absoluter AV-Versatz <100 ms. Keine bestehende feste Tonlatenzgrenze; Audio separat messen, nicht als bestanden behaupten. Diese Ziele sind Laborziele, keine Produktabnahme.

## Ausstattung und Aufbau (ohne Änderung an den Clients)

- Pi/Kamera/Mikrofon und Android Alpha 28, gewohntes WLAN, vorhandene Labor-PKI.
- Unabhängige Kamera oder zweites Smartphone, Stativ, normale Videoaufnahme mit Audio bei mindestens 60 fps empfohlen (120 fps falls echte Tonspur und Echtzeit-PTS verfügbar). Kein Zeitlupenmodus mit gestreckter Zeit oder fehlender Tonspur. 30 fps möglich, aber größere Unsicherheit.
- Zwei kleine Holzstücke als Klappe, kontrastreiche Markierung an der Kontaktfläche, Maßband. Alternativ ein gemeinsam ausgelöstes LED-/Klicksignal; optisch-akustischen Trigger zeitlich kalibrieren, keine unkalibrierte Bluetooth-/Browser-Wiedergabe als Zeitreferenz.
- Referenzklappe und Android-Display gleichzeitig im selben Bild der externen Kamera. Pi muss die Klappe gut sehen, Mikrofon möglichst nahe an der Klappe. Externe Kamera so positionieren, dass direkter Klack und späterer Lautsprecherton eindeutig hörbar sind. Keine Kopfhörer für diesen Messaufbau; Lautstärke auf einen sicheren, festen, gut messbaren Pegel, Abstand zur Pi-Mikrofonöffnung ausreichend, damit keine Rückkopplung oder mehrfaches Echo entsteht. Keine Kinder oder Personen aufnehmen, keine Aufnahmen aus dem Babyfon exportieren. FLAG_SECURE bleibt aktiv.
- Entfernungen zwischen Klappe und externem Mikrofon (d_ref) sowie Android-Lautsprecher und externem Mikrofon (d_phone) messen. Abstand Klappe–Pi-Mikrofon separat dokumentieren (Teil der hier definierten Audio-Gesamtlatenz). Bei Stereoaufnahme gleiches Mikrofonsignal für beide Töne oder Kanäle zuvor auf relative Verzögerung prüfen.

```text
   Klappe (sichtbar + Klack) -----> Pi-Kamera / Mikrofon
          |                                  |
          | direkte Referenz                 | WLAN / WebRTC
          v                                  v
   Externe Kamera + Ton <------------ Android-Display + Lautsprecher
          (beides gleichzeitig im selben Mitschnitt)
```

## Ablauf

1. Kontrollclip: 3 Klackereignisse bei laufender Verbindung, mit mindestens 3 s Abstand. Video muss Referenz und Display deutlich zeigen; Tonspur muss je Klack zwei unterscheidbare Signale (direkt und wiedergegeben) enthalten. Wiedergabe auf dem Smartphone nicht mit Rückkopplung verwechseln. Keine Messung bei Clipping, nicht zuordenbaren Echos oder unklaren PTS. Geräuschpegel nicht unnötig erhöhen. Erst dann Hauptmessung.
2. Pi im child-client-Verzeichnis wie bisher starten, PHONE_IP setzen, App identisches 600-s-Profil:

```bash
bash scripts/test_android_real.sh --confirm-real-media \
  "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP" \
  hw:CARD=adau7002,DEV=0 --seconds 600 --buffer-ms 160
```

3. Nach bestätigtem Livebild etwa 10 s warten; im ersten Messfenster 10 einzelne Klacks in unregelmäßigen Abständen von 3–5 s (z.B. 10–60 s der Medienmessung). Für jeden Versuch die Ereignisnummer notieren. Am Ende des 10-min-Laufs zweites Messfenster (z.B. 530–585 s), wieder 10 Klacks. Zwei externe Clips genügen; keine 10-min-Aufnahme erforderlich. Keine Änderungen an App, Bildrate, Lautstärke oder WLAN während der Messung. Kein absichtlich ausgelöster Reconnect; bei Abbruch/Recovery separat dokumentieren und normale Referenzmessung wiederholen.
4. Normales STOP/DONE am Profilende, Pi- und Android-TXT-Logs sichern. Externe Clips lokal behalten; nur Testobjekt/-signal, keine Veröffentlichung oder automatische Übertragung. Die CSV mit Messdaten kann ohne Medien hochgeladen werden. Wenn der Nutzer eine externe Testaufnahme ausdrücklich zur Analyse bereitstellt, ist das eine getrennte Laboraufnahme, keine Änderung der Produkt-Aufzeichnungsanforderung.
5. Metadaten notieren: Commit, Testprofil, Pi-/Android-Lognamen, Aufnahmemodus/effektive FPS/Audio-Abtastrate, variable oder konstante Bildintervalle, PTS-Zeitbasis je Clip, Distanzen samt Toleranz, Lautstärke, Lichtbedingungen, etwaige Warnungen, Messunsicherheiten. Geräteuhren werden nicht synchronisiert; Differenzen nur innerhalb desselben externen Clips und derselben Spur bilden.

## Auswertung (manuell markierte Zeitintervalle, keine automatische Bilderkennung)

Für jedes Ereignis vier Zeitintervalle in ms auf der realen Wiedergabezeit des externen Clips bestimmen. Video: letzte Aufnahme ohne sichtbaren Kontakt und erste mit Kontakt, jeweils an Referenz und Display. Tatsächliche Frame-PTS nutzen, nicht blind Frameindex/nominale FPS; beim Display die erste eindeutige Kontaktänderung im Babyfonbild, nicht UI-Text oder Standbild. Bei Bewegung/Belichtung unsicheres Intervall erweitern. Audio: in der Wellenform früheste/späteste plausible Flanke des direkten und des wiedergegebenen Klacks markieren (gleiches Audiosignal, keine Peaks verschiedener Echos). Audio-Zeitursprung darf vom Video-Zeitursprung abweichen; innerhalb jeder Spur muss er für beide Signale gleich sein. Ein konstanter Aufnahme-A/V-Offset kürzt sich heraus; nichtlineare Zeitfehler, Belichtung, Rolling Shutter und mehrdeutige Onsets nicht.

Optional PC mit ffprobe: Frame-Zeiten (Sekunden) lokal ermitteln, z.B.
```bash
ffprobe -v error -select_streams v:0 -show_frames \
  -show_entries frame=best_effort_timestamp_time -of csv=p=0 clip.mp4
```
Framegenauen Player und Audio-Wellenformeditor verwenden. Bei VFR, fehlenden Zeitstempeln oder Zeitlupenexport erst echte Zeitbasis prüfen. Audiospur ggf. lokal als WAV extrahieren, ohne Zeitstreckung; für die Differenz innerhalb der Audiospur ist ein konstanter Offset unerheblich.

CSV-Vorlage [p09_measurements.csv](p09_measurements.csv), UTF-8, Komma als Feldtrenner, Punkt als Dezimalzeichen, Zeitangaben in ms. Für jedes der 20 geplanten Ereignisse eine Zeile (early/late, eindeutige ID, status=ok/missing/ambiguous/pending). Fehlende oder mehrdeutige Ereignisse nicht löschen oder durch schönere Ersatzwerte verschweigen, Grund in note. Alle vier Intervallpaare für ok ausfüllen. Mehr Ereignisse zulässig. Keine Medien im CSV.

Definitionen (jeweils relative Zeitdifferenzen, in ms):
- Video = Displaykontakt minus realer Klappenkontakt (Glas-zu-Glas bezogen auf sichtbares physisches Ereignis).
- Audio = wiedergegebener Klack minus direkter Klack + 1000*(d_ref-d_phone)/c. c ungefähr 343 m/s, Korrektur der unterschiedlichen akustischen Wege zum externen Mikrofon. Beinhaltet den Schallweg Klappe→Kinderclient; kein reiner Mikrofon-zu-Lautsprecher-Wert. Bei 1 m Wegdifferenz ca. 2,9 ms.
- AV-Versatz = Audio minus Video; positiv: Audio später als Bild. Durch denselben mechanischen Trigger sind Referenzereignisse näherungsweise gleichzeitig; bei abweichendem Stimulus dessen Restunsicherheit mitführen. Keine Ableitung aus WebRTC RTT oder Jitterbuffer.
- Für jedes Intervall Differenzgrenzen bilden: [Empfänger_min−Referenz_max, Empfänger_max−Referenz_min]. Um Zusatzunsicherheit erweitern (video-extra-ms/audio-extra-ms als konservative Fehlergrenze für die gesamte jeweilige Differenz, nicht als pro-Frame-Wert). Ton-Korrektur als Intervall mit gemessener Distanztoleranz und 330–350 m/s. AV-Intervall = [Audio_min−Video_max, Audio_max−Video_min]. Diese konservativen Grenzen sind keine statistischen Konfidenzintervalle.
- Bei 60 fps ein Frame ≈16,7 ms. Zwei gleich lange Frameintervalle liefern allein eine Differenzbreite ≈33,3 ms. Zusatzunsicherheit für Rolling Shutter/Belichtung/Zeitbasis muss begründet werden (z.B. zunächst 17 ms für die Video-Differenz, nur bei überprüftem normalen Aufnahmemodus und gleichartiger Abbildung; sonst höher). Audio-Zusatzunsicherheit z.B. 5 ms nur bei klaren Flanken und dokumentierter Zeitbasis, andernfalls erhöhen. Diese Werte nicht als automatisch kalibrierte Gerätegenauigkeit verstehen. Abstandstoleranz je Entfernung angeben.

## Offline-Auswertung

Hilfsprogramm nur Standardbibliothek, kein Zugriff auf Video/Audio, keine Änderung der Clients. Vom Repository-Hauptverzeichnis auf dem PC (Python >=3.11):

```bash
PYTHONPATH=child-client/src python3 -m babycam.media.p09_analysis messwerte.csv \
  --ref-m 0.60 --phone-m 0.70 --distance-error-m 0.05 \
  --video-extra-ms 17 --audio-extra-ms 5 > p09-result.json
```

Beispielabstände und Unsicherheiten durch tatsächlich gemessene/begründete Werte ersetzen. Unter Windows ohne WSL alternativ aus child-client: `$env:PYTHONPATH="src"` in PowerShell, dann `python -m babycam.media.p09_analysis ...`. CSV kopieren, Vorlage nicht überschreiben. Ergebnis: einzelne Intervalle, Min/Median/Max der Mittelpunktsschätzungen je Fenster und insgesamt, konservatives Medianintervall, Differenz der frühen/späten Mediane (kein Beweis linearer Drift), Anzahl fehlender/ambiger Ereignisse. Exit 0 bedeutet Auswertung erfolgreich, nicht automatisch bestanden; JSON-Feld target_status entscheidet. Fehlerhafte Eingaben Exit 2.

P09 vorläufige Laborbewertung: mindestens 10 gültige Ereignisse je Fenster, keine verschwiegenen/fehlenden Ereignisse, alle Video-Obergrenzen <500 ms, alle AV-Intervalle vollständig innerhalb (-100,100) ms. Bei sicherer Zielüberschreitung fail, bei Überlappung einer Zielgrenze oder unvollständiger Messung inconclusive. Dieses konservative Kriterium ist vorgeschlagene Operationalisierung von T19, keine neue Produktanforderung. Eine erfolgreiche numerische Auswertung ersetzt weder normalen STOP/DONE noch visuelle/hörbare Prüfung und dokumentierte Aufnahmekalibrierung. Tonlatenz separat reporten, keine neue Schwelle. Messung bei störungsfreier Standardroute wiederholen, bei großer Unsicherheit höhere echte FPS oder besseres unabhängiges Messgerät nutzen.

## Ergebnisablage

CSV, p09-result.json, beide Diagnoseprotokolle und Metadaten zur Auswertung bereitstellen. Externe Clips nur bei Bedarf und bewusster Freigabe, lokal aufbewahren. Noch keine physische P09-Abnahme. P08/P10 und IPC-v5-Produktintegration unabhängig offen.
