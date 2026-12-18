# AV1 – Bild und Ton im D10c-Labor

Der Ton kam beim bisherigen Versuch über den eingebauten Telefonlautsprecher gleichbleibend spät. Die Ursache und die Größe des Versatzes sind offen. AV1 ändert weder Codec, Puffer, Takt, Freigaben noch Wiedergabe. H.264 und Opus bleiben aktiv.

## Software und Integration

- Python-Tests prüfen die Streamzuordnung, die relative Zeitbasis, die Abtastgrenze und den Ausschluss von Medieninhalten. Android-Tests prüfen Differenzen, Zählerrücksetzung, fehlende Werte und begrenzte Historie.
- Mit `bash child-client/scripts/build_native.sh /tmp/bc-av1 ON` im sauberen Labor-Buildverzeichnis laufen auch die nativen Tests. Der synthetische RTCP-Test prüft Senderbericht, RTP-Überlauf, CNAME und Quellenwechsel.
- Hardware- und Ende-zu-Ende-Nachweis offen. Voraussetzung sind derselbe Branch auf Pi und Android, ein provisioniertes Testpaar und die bisherigen authentifizierten D10c-Laborparameter. Kein Test am Kind.

## Reproduzierbarer Versuch

Als Laborbenutzer im Repository CONFIG auf die bisherige Labor-Konfiguration und PHONE_IPV4 auf die WLAN-Adresse des Telefons setzen. Wie im N4-Referenzlauf bleiben Bewegung und VOX während des Tests deaktiviert. Die App mit der passenden Dauer verbinden. Bei abweichendem Medienpfad zusätzlich die bisherige Option --media-config angeben.

```bash
bash child-client/scripts/test_android_runtime.sh --confirm-real-media \
  "${CONFIG:?D10c-Konfiguration fehlt}" "${PHONE_IPV4:?Telefonadresse fehlt}" \
  --interface wlan0 --seconds 60 --lab-no-motion --lab-no-vox --lab-reference-start \
  --rtp-gate native --native-audio --trace-av
```

1. Zunächst 15 Sekunden mit --seconds 15 prüfen. Beide Spuren müssen fortschreiten, der Empfänger muss sauber stoppen. Im Pi-Log nach AV1 und im Android-Medienexport nach AV1 t_ms suchen. Fehlende SR oder unbekannte CNAME als offene Diagnose markieren.
2. Einen Kontrolllauf ohne --trace-av und drei Messläufe mit je 60 Sekunden durchführen. WLAN, Stellung, Beleuchtung, Ausgabegerät und Lautstärke konstant halten. Keine Bluetooth-Ausgabe. Pro Lauf beide Logs, App-Version und erfolgreiche oder abgebrochene Laufzeit zuordnen. Bei Abbrüchen zuerst Ursache klären.
3. Eine Testperson schließt vor der Kamera zwei gut sichtbare Klappen mit kurzem Klick, etwa bei Sekunde 5, 15, 30, 45 und 55. Telefon akustisch vom Originalklick trennen. Mit einem zweiten Gerät nur Display und Lautsprecher gemeinsam aufnehmen. Einen Modus mit synchroner Tonspur und bekannten Zeitstempeln verwenden. Zeitlupe ohne Originalton ist ungeeignet. Keine automatische Aufzeichnung im Babyfon.
4. Vor und nach dem Versuch dieselbe Klappe direkt mit dem Messgerät bei vergleichbarem Abstand aufnehmen. In der Originalzeitachse den ersten Kontakt im Bild und die erste Flanke im Ton bestimmen. Pro Ereignis Δ = Tonzeit minus Kontaktzeit minus Median der Direktmessungen. Positiv bedeutet Ton zu spät. Abweichende Schallwege und Auflösung beider Kameras als Unsicherheit angeben. Bei 25 fps kann die Kinderkamera bereits rund 40 ms Rasterfehler beitragen.
5. Median, Spannweite, Anzahl und Verlauf je Lauf angeben. Bei gleichbleibendem Δ über mehrere Starts die feste Verzögerung untersuchen. Bei wachsendem Δ die Takte und Warteschlangen prüfen. Bei Sprüngen mit Quellenwechseln oder Pufferänderungen korrelieren. Optional später LED und Schallgeber mit gemeinsamem Auslöser separat validieren. Keine GPIO-Änderung in AV1.

## Felder und Grenzen

**Pi** schreibt nach Sitzungsende relative Nanosekunden und Stichproben etwa einmal pro Sekunde. Nach einem harten Abbruch können sie fehlen. Zeitbasis ist der Live-Start, PTS beziehen sich auf die Pipeline-Zeit am Start. Die Uhren von Telefon und Pi dürfen nicht direkt subtrahiert werden.

| Messpunkt | Auswertung |
|---|---|
| pcm, opus_in | pcm_start ist die ALSA-Schätzung anhand von Hardwarezeit, avail in Frames und 960 gelesenen Samples. pcm_end liegt 20 ms später. t ist die Rückkehr der Aufnahme bzw. Übergabe an Opus. queue_age misst ab Lesefortschritt bis zum Opus-Push. |
| video, audio mit seq | sensor_delta ab erstem erfassten Sensorwert, capture auf monotoner Zeitachse. Bei Audio wird der erste PCM-Zeitpunkt mit 20 ms je Paket fortgeschrieben. Diese Zuordnung bleibt eine Hypothese. encoded ist die Beobachtung am Encoderausgang, codec_pts die Codec-Zeit. push minus encoded misst den Weg zur Übergabe. push_cost umfasst den Aufruf und anschließende Buchführung. |
| video, audio mit rtp_pts | Stichprobe am RTP-Gate nach erfolgreicher Prüfung, erstes Paket einer Liste. ticks ab erstem beobachteten Paket derselben Quelle. Bei reset neu beginnen. Video mit 90 kHz und Audio mit 48 kHz umrechnen. Nur passende PTS miteinander vergleichen. |
| video_sr, audio_sr | RTCP vor Verschlüsselung am internen rtpbin. ntp_delta bezieht sich auf den ersten erfassten Senderbericht beider Spuren. Für eine RTP-Probe gilt näherungsweise Senderzeit = ntp_delta + (ticks der Probe − ticks des SR) × 10⁹ / Taktrate. Senderzeit minus rtp_pts pro Spur vergleichen. Nur innerhalb derselben Quelle auswerten. |
| same_msid, same_cname | Gleichheit der Stream-IDs im Angebot bzw. CNAME in SDES. None und −1 bedeuten unbekannt. rtcp_pads=0 bedeutet fehlenden Messzugang. Gleiche Kennungen beweisen keine synchrone Wiedergabe. |

**Android** berechnet jb_ms, target_ms und min_ms aus der Differenz kumulierter Verzögerungen geteilt durch den Zuwachs ausgegebener Einheiten. decode_ms und processing_ms beziehen sich auf dekodierte Frames. Diese Zeiten können sich überlappen. sink und rendered sind Fortschrittszähler. render_callbacks zählt die Bestätigungen des Renderer-Threads im UI-Takt. render_age_ms misst die Zeit seit der letzten Bestätigung. Ein Sink-Callback ist kein Bildschirmzeitpunkt. media_route_hint ist ab API 33 die von Android vorgesehene Medienroute.

estimated_audio_minus_video_ms vergleicht geschätzte Playout-Zeitstempel aus demselben Statistikbericht. Weder diese Differenz noch die Differenz der Jitterpuffer misst den physikalischen Versatz. Fehlende oder mehrdeutige Daten bleiben ?. Ohne belastbare Messung keine feste Kompensation. Keine Rohkennungen, Pakete, Adressen oder Aufnahmen in Testberichte übernehmen.

## AV1.5–AV1.9 – Vergleich mit Alpha 29

Die 15-s-Referenz vom 18.12.2026 ergab 137,5 ms Audio- und 49,5 ms Video-Pufferzeit im Intervallmittel. Der Ton war subjektiv verspätet. Die Differenz ist kein Messwert für den physikalischen Versatz.

- Vor dem Lauf die native Bibliothek mit Audio neu bauen und die Android-App vom gleichen Commit installieren. Den oben angegebenen 60-s-Befehl verwenden. Profil, Lautsprecher und Lautstärke (3/25 am Referenzgerät) beibehalten.
- AV1.5 zählt RTCP-Puffer (einschließlich Listenelementen), Listen, Teilpakete, Rahmenfehler, SR und SDES unabhängig von der Zuordnung. Bei buffers=0 Messzugang prüfen. Bei sr=0 trotz Puffern ist kein vollständiger SR nachgewiesen. unknown_sr und unknown_name getrennt prüfen.
- AV1.6 beobachtet zusätzlich send_rtp_src am rtpbin mit dem festen D10c-Profil PT 96/97. rewrites zählt abweichende Quellen beim Start einer Ausgangsquelle. Bei outgoing=1 die SR-Ticks ausschließlich mit video_out bzw. audio_out vergleichen, sonst mit den Gate-Werten. Nach reset neu beginnen. Für die Auswertung je Spur mindestens zwei gültige SR und eindeutige CNAME-Zuordnung verlangen. Bei fehlenden Daten keinen Offset ableiten.
- AV1.7 zählt je Intervall zur Verlangsamung eingefügte und zur Beschleunigung entfernte Samples, verdeckte Samples und Verdeckungsereignisse. Mit jb_ms und target_ms vergleichen. Bei 48 kHz entsprechen 48 Samples einer Millisekunde.
- AV1.8 nutzt optional media-playout. device_playout_ms ist die Änderung von totalPlayoutDelay geteilt durch die Änderung von totalSamplesCount in Millisekunden. synthesized_events zählt Syntheseereignisse. playout_step_ms zeigt den Fortschritt der geschätzten Präsentationszeit je Spur. Fehlende Werte bleiben ?. Keine absolute Uhrzeit exportieren. Die tatsächliche Lautsprecher- und Displayausgabe weiterhin extern mit der Klappe prüfen.
- AV1.9 je 60-s-Lauf die ersten und letzten zehn Mediensekunden getrennt vergleichen. Pro Fenster Puffer, Korrektursummen, Ausgabeverzögerung, SR-Zuordnung und externes Δ protokollieren. Fehlende Zähler und Quellenwechsel markieren. Zusätzlich Paketverluste, Freezes, CPU, Temperatur und regulären Abschluss prüfen. Bei Abbruch Lauf separat dokumentieren. Hardwarevalidierung offen.

Mit `python3 child-client/scripts/av1_compare.py ANDROID_LOG.txt` die Android-Fenster auswerten. Nur vollständig im Fenster liegende Intervalle zählen. Zeiten sind ungewichtete Mittel, Samples Summen über verfügbare Werte, n ist deren Anzahl. Bei Kurzläufen können Fenster überlappen. Die beobachtete Zeitspanne ersetzt die Abschlussprüfung im D10c-Bericht nicht.
