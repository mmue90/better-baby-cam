# D10c – Wiederverwendbare Performance- und Stabilitätstests (Alpha 20)

Stand 13.12.2026. Nur beaufsichtigtes Labor ohne Kind; kein Produktmonitoring. Implementiert, CI und Geräteprüfung offen. Grundlage: erfolgreiche Alpha-19-Normalpfad-, STOP- und Wiederaufbauprüfung, senderseitiger Cleanup bei WLAN-Verlust. Kein Dauerlauf bisher nachgewiesen.

## Profile und Start

Ein Sender, ein Android-Empfänger, bestehende provisionierte PKI, normale direkte WLAN-Route. PC aktualisieren, nur child-client zum Pi synchronisieren, Android auf Alpha 20 aktualisieren. Bestehende Dienste kontrolliert stoppen. Identische Dauer auf beiden Seiten auswählen. Keine neue Installation erforderlich (bestehende Laborabhängigkeiten). Bildschirm bleibt während Test aktiv; kein Hintergrundbetrieb. Reale Medien nur nach ausdrücklicher Bestätigung, Kamera auf Testobjekt, Mikrofon nur Testgeräusche.

| Profil | Sekunden | Zweck |
|---|---:|---|
| Kurztest | 15 | Regression des Normalpfads |
| Performance | 60 | erste Ressourcenmessung |
| Stabilität | 600 | Raten, Puffer, Drift |
| Dauerlauf | 3600 | Speicher-/Temperaturtrend, Stabilität |

```bash
bash scripts/test_android_real.sh --confirm-real-media \
  "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP" \
  hw:CARD=adau7002,DEV=0 --seconds 60
```

Optionales WLAN-Interface vor --seconds, Standard wlan0. Ohne --seconds bleibt 15 s. App: Einstellungen → Diagnose → D10c – echte Kamera und Mikrofon (Laufzeit wählen) → identisches Profil → provisionierter Server. Erst 15 s (neue Lebenszeichen und UI), dann 60 s, danach 600 s und erst bei stabilen Ergebnissen 3600 s. Bei Überhitzung, Strom-/Akku- oder Medienproblemen abbrechen. Keine Aussage über thermische Sicherheit allein aus SoC-Temperatur.

## Transport- und Zeitvertrag

- Nur D10c-Laborprotokoll auf ALPN babycam-real-media-lab/2 geändert, v1 bewusst inkompatibel; beide Endpunkte aktualisieren. A3b/A3c und WSS bleiben unverändert. Kein automatischer Fallback.
- Authentifizierte READY-Variante ready15/ready60/ready600/ready3600 muss exakt zum gewählten Pi-Profil passen. Erst danach Gate öffnen, Quellen neu starten. Kontrollnachrichten auf mTLS: alive (etwa jede Sekunde nach geprüften RTCStats) oder stop, strikt typisiert ohne zusätzliche Felder.
- Erste Alive-Frist 10 s ab Medienfreigabe, danach 5 s zwischen eingelesenen Lebenszeichen; bei ausbleibendem Fortschritt, Peer-/Routenfehler, unzulässigen Nachrichten oder absoluter Medienfrist fail closed. Lokale Übergabe hat erneuerbare 15-s-Lease ausschließlich in diesem expliziten Laborpfad; bei Ablauf, Quellenstale oder Widerruf nicht wiederbelebbar. Kein pauschales Verlängern bisheriger 90-s-Lease-Obergrenze. Sender-absolute Medienfrist Dauer+30 s, äußerer Prozess-Timeout Dauer+145 s, Android-Gesamtfrist Dauer+75 s. Bestehende native Grenzen, Gate/PTS und Cleanup bleiben. Fristen sind implementiert, keine garantierten physikalischen Reaktionszeiten; native Blockaden/OS-Scheduling bleiben möglich. Der 15-s-Test bleibt in der Auswahl und im CLI Standard, nutzt nun auch v2-Lebenszeichen.
- Keine automatische Wiederverbindung nach Fehler. Neue Sitzung neu authentifizieren. STOP/DONE nur regulär, Fehlerexit bei Verlust. Keine Wiederbelebung von Frames aus abgelaufenen Quellen. Keine Änderung der Auflösung, Bildrate oder H.264-Level-Prüfung.

## Ergebnisse und Export

Pi: bisherige Datei babycam-D10c.*.log enthält zusätzlich D10c METRICS JSON-Zeilen bei Start, alle 10 s und am Ende. Prozess-CPU in Prozent **eines** Kerns (kann >100 % sein), RSS aktuell/Maximum KiB, thermal_zone0 in °C falls verfügbar, Quell-Pushes/Bytes/IDR, erste/letzte geschätzte Aufnahme-/Codec-Zeit, maximale Quelllücke und Aufnahme-bis-appsrc-Übergabe, abgetastete obere appsrc-Belegungsgrenze und Handoff-/RTP-Gate-Statistik. Keine Nutzdaten. Getrennte Sender-/tee-Exitcodes und TCP_ACCEPT/TLS_HANDSHAKE, Ende: Zeit seit READY, Alter letztes empfangenes Lebenszeichen am Gate-Widerruf und Cleanup-Dauer. Nicht die physische WLAN-Abschaltzeit. Messwerte sind pro Prozess, nicht gesamtes Betriebssystem.

Android: Fortschritt, finale Ergebnisansicht und bounded Zeitreihe im RAM, keine automatische Speicherung. Nach bestätigter Renderer-/EGL-Freigabe Videoansicht entfernt, FLAG_SECURE aufgehoben, Ergebnisfenster screenshotfähig. Während echter Livekamera bleibt FLAG_SECURE aktiv; bei unbestätigter Freigabe auch danach. Vollbild-Dialog nutzt verfügbare Fläche mit Systemleisten/Displayausschnitt; Bildseitenverhältnis bleibt erhalten. Kopieren bzw. Exportieren nach Ende, auch unter Einstellungen → Diagnose → Letztes Medienprotokoll. TXT-Export enthält App-Build und Profil, Endergebnis sowie etwa alle 10 s Zähler, CPU-Zeit, PSS und Java-Heap, RTT/Jitter/Paketverlust, Jitterbuffer-Zähler (falls bereitgestellt) und relative Ereigniszeiten. Nur aktuelle Sitzung im RAM, beim nächsten Test ersetzt, bei Prozessende verloren. Export/Clipboard ausdrücklich manuell.

Offline auf PC oder Pi (Python 3.11+, keine zusätzlichen Pakete, aus child-client):

```bash
PYTHONPATH=src python3 -m babycam.media.real_lab_summary PI_LOG --android-log ANDROID_LOG
```

Windows PowerShell:

```powershell
$env:PYTHONPATH="src"
python -m babycam.media.real_lab_summary PI_LOG --android-log ANDROID_LOG
```

Android-Datei optional. JSON-Ausgabe mit Quellraten, Ressourcenbereichen, Gate und Receiver-Messwerten. Nur Logs derselben Sitzung zusammen verwenden (Profilabgleich, unabhängige monotone Zeiten, keine automatische Zuordnung gleicher Profile). Nicht verfügbare Statistiken sind unbekannt; ein fehlendes Schlussprotokoll ist kein Erfolg.

## Wiederverwendbare Abnahme

| Test | Aktion | Erwartung / Nachweis |
|---|---|---|
| P01 | 15 s regulär | Sicht-/Hörtest, Raten im bestehenden Toleranzband, DONE, Exit 0, Gate geschlossen, keine Fehler |
| P02 | 60 s regulär | P01 + Start-/Intervall-/Endmetriken; Screenshot nach Ende, TXT exportierbar |
| P03 | 600 s | P01 + Trend, keine steigende Queue, keine Handoff-/RTP-Fehler, keine systematische Ratenabweichung |
| P04 | 3600 s beaufsichtigt | P03 + Speicher-/Temperaturtrend, keine nachhaltige Akkuproblematik oder thermische Auffälligkeit |
| P05 | STOP während Livebetrieb | Bild/Ton enden, DONE, Exit 0, beide Quellen und Pipeline bereinigt |
| P06 | WLAN-Verlust während Livebetrieb | Android zeigt Fehler, Bild/Ton enden, kein DONE, Gate geschlossen, Cleanup, Exit ungleich 0; Zeit von tatsächlichem Abschalten bis Anzeige und Gate-Widerruf getrennt messen |
| P07 | Neue Sitzung nach P06 | erneute explizite Authentifizierung, kein alter Frame, neuer READY |
| P08 | bewusst unterschiedliche Profile | Abbruch vor Medienfreigabe, null zugelassene RTP-Ereignisse |

P06 wiederholen, ideal kontrolliert WLAN auf Router/AP-Seite für Smartphone unterbrechen, damit UI nicht durch Android-Einstellungen pausiert; extern Stoppuhr/Referenzzeit für Unterbrechung und sichtbaren Fehler protokollieren. Lebenszeichen-Alter aus Pi-Log ist Ersatzmessgröße, nicht tatsächliche Ausfallzeit. Android-Network-Guard kann bei UI-Wechsel separat abbrechen. Physische Latenz und AV-Sync nicht aus WebRTC RTT oder Quell-PTS ableiten.

### P09 – AV-Sync und Glas-zu-Glas-Latenz (separates Messverfahren)

Im Labor ein wiederholbares sichtbares und hörbares Testsignal verwenden, z. B. ein mechanischer Klack mit gleichzeitig sichtbarem Kontakt oder ein LED-/Tonsignal aus demselben Trigger. Referenzobjekt und Smartphone-Display gemeinsam mit externer Kamera aufnehmen, nur Testobjekte, keine Personen/Kind; für Audio eine gemeinsame externe Tonzeitbasis verwenden. Optional 60 FPS oder höher mit tatsächlicher Audioaufzeichnung; Aufnahmemodus und Messauflösung dokumentieren. Referenz und wiedergegebenes Signal im selben externen Mitschnitt auswerten, mindestens zehn Ereignisse am Anfang und Ende eines längeren Laufs. Videoverzögerung = erster sichtbarer Empfängerwechsel minus Referenzwechsel; Audioverzögerung = Empfängerton minus Referenzton, akustische Laufwege berücksichtigen. AV-Versatz = Audioverzögerung minus Videoverzögerung (positiv: Audio später). Median, Min/Max und Messunsicherheit angeben. Kein integrierter Medienmitschnitt, keine automatische Behauptung zur physikalischen Synchronität. Bei fehlender unabhängiger Referenz bleibt P09 offen.

Sicherheit, gemessene Reaktionszeit, mehrere Geräte, IPC-v5-Integration und produktive Alarmierung bleiben eigene Abnahmen.


## Alpha 20 – P01/P02/P03/P05 und erweiterte ICE-Diagnose (Alpha 21)

- P01 15 s und P02 60 s technisch bestanden (Pi und Android). P02: 24,9 FPS / 47971 Samples/s, Pi 124,35 % eines Kerns, RSS max abgetastet 96,83 MiB, SoC max 46,16 °C, 12 Video-/2 Audio-RTP-Verluste laut Android; keine Handoff-/Gate-Fehler.
- P03 (babycam-D10c.zaLeIEXE.log, babycam-medien-1797201931604.txt): Abbruch bei Android t=557,876 s, rund 547,823 s nach Messbeginn. PAIR_NOT_SUCCEEDED, Sender SIGNALING_EOF, Gate-Widerruf 549,157 s nach READY, letztes Alive 0,606 s alt, Cleanup 0,859 s, Exit 1. 13718/27448 Pushes, Handoff geschlossen/leer, kein Fault. Video-appsrc obere Schranke 4/4 erstmals bei 241,331 s gemeldet, danach weiter gelaufen; keine nachgewiesene Überlaufursache. Pi CPU 122,86 % eines Kerns, RSS max abgetastet 97,54 MiB, SoC max 57,458 °C. Android verdeckte Samples 960 bis vor der letzten Störung, dann 14395 und zuletzt 46776. Konkreter ICE-Zustand unbekannt, echte kurzzeitige Übertragungsstörung plausibel, kein Nachweis zur Ursache oder Wiederherstellbarkeit.
- P05 (babycam-D10c.xBHj99yf.log, babycam-medien-1797202117373.txt): 60-s-Profil manuell nach 6,230 s Medienfreigabe abgebrochen, 142/301 Pushes, letztes Alive 0,561 s alt, Cleanup 0,855 s, Handoff leer/geschlossen, RTP-Gate geschlossen, keine Faults, Sender/tee Exit 0; Android bestätigt Benutzerabbruch und Sender-Cleanup, Audioausgabe beendet. Technisch bestanden, nicht als voller 60-s-Lauf zählen.
- Alpha 21: ausschließlich D10c-Diagnose erweitert. Android-Observer zeichnet ICE-/PeerConnection-/Gathering-/Signaling-/Receiving-Wechsel auf, ausgewählte RTCStats-Transporte vor unveränderter Paarprüfung auswerten: DTLS/ICE/Paarzustand, Kandidatentyp/Protokoll/Adressübereinstimmung ohne konkrete Adresse, nominated/writable, Consent-/Request-/Response-/RTP-nahe Paket-/Bytezähler soweit verfügbar, RTT, beobachtete Paarwechsel ohne IDs. Getrennte letzte Beobachtung und letzte bestandene Prüfung, separater Ringpuffer (128 Ereignisse), Endmarker/Alive-Sendealter auch bei vollem Messprotokoll. Pi: GStreamer-Zustandsabfrage (Peer/ICE/Gathering/Signaling, optionale DTLS-Transportzustände je Pfad), Änderungsausgabe begrenzt, finaler Snapshot nach Gate-Widerruf vor Cleanup. Keine get-stats-Promise am Sender; kein unabhängiger Nachweis des ausgewählten Paars auf Pi. Polling kann kurze Wechsel verpassen, fehlende Felder unbekannt. Kein SDP, IP, native Rohstats, Medien oder Schlüssel im Diagnoseexport. Kein Protokollwechsel, keine Toleranz-/Timeout-/Lease-/Pufferänderung, kein automatisches Wiederverbinden. Alpha 21 plus aktualisierter child-client für vollständige Diagnose. Regressionstests ergänzt; CI/Hardware offen. Nächster Schritt P03 wiederholen; bei Abbruch letzte geprüfte und fehlerhafte Snapshots sowie Pi-Zustände vergleichen. P04 zurückgestellt; P06–P09 offen.


## Alpha 21 – zwei VIDEO_FRAME_STALE-Abbrüche; Alpha 22 Diagnose/Cleanup

- Test mit Anruf (babycam-D10c.VAITrxc5.log / babycam-medien-1797251196040.txt): Medienfreigabe 36,242 s; Video REAL_APPSRC_FULL, 881 erfolgreiche Pushes bei 882 Handoff-Entnahmen; Audio 1792 Pushes; appsrc obere Schranken Video 4/4, Audio 8/8. Android VIDEO_FRAME_STALE, letzte ICE-/DTLS-/Host-UDP-Prüfung bestanden, keine beobachteten Paarwechsel. REAL_SOURCE_CLEANUP_UNVERIFIED war im bisherigen Code bei jedem Quellfehler zwingend; tatsächlicher Cleanup damit nicht nachweisbar. Medienlautstärke am Ende 0/25; Zeitpunkt und kausale Wirkung des Anrufs nicht erfasst.
- Weiterer Test (babycam-D10c.1tcthvQV.log / babycam-medien-1797251622691.txt): Medienfreigabe 80,755 s, 2006/4027 Pushes, appsrc obere Schranken 3/4 und 2/8, kein Quell-/Handoff-/Gate-Fehler, Android VIDEO_FRAME_STALE bei t=88,859 s (Wächter), letzter geprüfter ICE-/DTLS-/Host-UDP-Status t=88,357 s erfolgreich, keine beobachteten Paarwechsel, Pi SIGNALING_EOF, Cleanup 0,853 s bestätigt, Exit 1. Audio-Endlautstärke 0/25, Ursache unbekannt. Kein Nachweis eines Anrufs beim zweiten Test. Medien-RTP-Eingang am Sender ist kein Versand-/Empfangsnachweis. P03 weiterhin offen; keine Aussage über dauerhaft stabile Medien.
- Alpha 22: getrennter Status für Medienquellenfehler und native Freigabe je Kamera, H.264-Encoder, ALSA, Opus; Quellfehler vor Cleanup erfassen und Gate schließen, Cleanup unabhängig anhand erfolgreich ausgeführter Freigaben und beendeter Worker prüfen. Startfehler mit nicht unabhängig nachweisbarer Bereinigung konservativ unverified. SOURCE_CLEANUP (Ressourcen/Quellfehler/Cleanup-Fehler/Worker), PRIMARY_FAILURE und PIPELINE_CLEANUP separat. Bei Fehler nie DONE, selbst wenn STOP zeitgleich eintraf. APPSRC_REJECT protokolliert tatsächlich abgetastete Buffer-/Byte-Belegung, Grenzwerte, Größe/Alter/Sequenz/Keyframe des abgewiesenen Objekts, Alter des letzten Pushs (keine Medieninhalte). Keine atomare Queue-Messung, keine Vergrößerung oder neue Warte-/Drop-Strategie. Automatisierte Tests simulieren volle Video-/Audio-Queues und getrennte Fehler inkl. Doppelfehler/Startfehler.
- Android: zusätzlicher begrenzter 128-Ereignis-Ringpuffer; Zeitstempel von Audiofokus-Anfrage/-Wechsel, AudioTrack-Start/Stopp/Fehler, AudioManager-Modus/Musiklautstärke/Mute bei Änderungen (Polling, kein Anruf-/Telefonzugriff), Lifecycle/Window-Fokus und Surface-Ereignissen. Separater letzter Frische-Snapshot plus erster eingefrorener Fehlerzustand (Roh-Sink-/akzeptierte Frames, Render-/Stats-/Video-/Audio-Alter und Zähler), Cleanup-Diagnose Peer/Factory/Renderer. Keine Änderung der bestehenden Freshness-Grenzen, Authentifizierung, ALPN, READY, Lease oder Heartbeat; keine neue Berechtigung, keine Medienmitschnitte. CI und Geräteprüfung offen.
- P10 Telefonanruf (zusätzlicher wiederverwendbarer Laborfall): bei aktiven Medien Anruf von zweitem Gerät auslösen; Zeitpunkt extern notieren; Varianten klingeln/ablehnen/annehmen/beenden und ausgehend separat prüfen. Export beider Logs, Audiofokus/Mode/Lifecycle/Frische und Sender-Reject/Cleanup vergleichen. Bei tatsächlichem Verlust muss Status nicht-live werden, Quellen widerrufen, Fehler erkennbar bleiben. Bestehende Labor-App bricht bei unzulässigem Zustand ab und erfordert neue explizite Sitzung; keine automatische Wiederaufnahme implementiert. Keine Aussage über Hörbarkeit nur aus AudioManager-/AudioTrack-Werten. Nach Regression 15 s und 60 s P03 ohne Anruf wiederholen, P10 separat. P04 zurückgestellt, P06–P09 offen.


## Alpha 22 Gerätebefund und Alpha 23 kontrollierte Erholung

Alpha 22 (babycam-D10c.Nl5vwWhY.log / babycam-medien-1797252960023.txt): P03 nach 14,822 s Freigabe bzw. 13,486 s Medienmessung abgebrochen. Android t=23,499 s pair=succeeded, t=24,080 s pair=in-progress, kein beobachteter Paarwechsel; ICE/Peer/DTLS verbunden, nominated/writable=true, Host/UDP und Adressen passend. Requests 9→10, Responses 9→9, Consent 8→9; weitere 117 Transportpakete / 111037 Bytes. Zusammenhang mit laufender Consent-Prüfung plausibel, Erholung nicht bewiesen. Letzte Frame-/Render-Alter 65/89 ms, kein Frischefehler; Audio-Modus NORMAL, Lautstärke 1/25, kein beobachteter Fokus-/Lifecycle-Verlust. Pi 356/724 Pushes, keine Pufferablehnung, Quell-/Handoff-/Gate-Fehler, SIGNALING_EOF. Alle vier Quellfreigaben, beide Worker, Pipeline, Android Peer/Factory und Renderer/EGL bestätigt (Pi Cleanup 0,882 s). P03 nicht bestanden; Cleanup bei tatsächlichem Quellfehler weiter hardwareseitig offen.

Alpha 23 – Laboränderungen, noch keine Produktfreigabe:
- Ausschließlich nach READY bei zuvor strikt bestandenem, unverändertem ausgewähltem Einzeltransport und Kandidatenpaar: in-progress darf maximal 1000 ms erneut geprüft werden, Abtastziel 100 ms. Identität (interne Transport-/Paar-/Kandidaten-IDs und Ports), Host/UDP, erwartete Adressen, ICE/DTLS connected, nominated/writable müssen vollständig stimmen. Fehlende Felder, anderer Zustand, geänderter Pfad, verlorene Peer-/WLAN-Verbindung oder Fristablauf: sofort fail closed. Keine ICE-Restarts, keine neue Sitzung, keine alternative Route. IDs/Ports nicht exportieren. Vor READY unverändert strikt.
- Während Nachprüfung Warnabdeckung statt LIVE, AudioTrack-Lautstärke temporär null, keine Alive-Erneuerung. Bestehende Quellenfreigabe bleibt zeitlich begrenzt; nativer Empfang/Decoder kann weiterlaufen, keine Behauptung über sofortiges Stoppen bereits nativer Pakete. Erst nach streng erfolgreicher Prüfung und frischem Medienfortschritt wieder anzeigen/AudioTrack auf normalen Gain zurücksetzen; keine neuen Fristen, Guard weiterhin aktiv. Audio-/Video- und Stats-Fristen unverändert, auch während Recheck. Kein automatischer Wiederaufbau nach hartem Fehler.
- Bei Video-Callback-Alter ab 500 ms oder Renderer-Alter ab 1000 ms frühere Warnabdeckung, Alive aussetzen. Keine Verlängerung der 1000/1500/2500-ms-Frischefristen, keine Wiederbelebung nach Ablauf. H.264-Labor-IDR-Intervall 12 statt 25 Frames (nominal 480 statt 1000 ms), SPS/PPS wiederholt; Standard-Encoder bleibt 25. Kann Decoder-Erholung nach Paketstörung beschleunigen, tatsächliche Ursache der VIDEO_FRAME_STALE-Abbrüche nicht nachgewiesen. Bitrateziel unverändert; tatsächliche Bitrate, IDR-Größe, Bildqualität, Puffer und Ressourcen erneut messen.
- Bei voller appsrc-Kapazität höchstens 40 ms Video / 20 ms Audio, Abtastung alle 5 ms, nur solange Objektalter unter 150 ms bei Nachprüfung, Gate/Stop weiterhin gültig, ursprüngliche Handoff-Lease erneut prüfen. Keine Puffervergrößerung, keine beliebige Frame-Verwerfung, keine Neuordnung. Persistenter Rückstau oder Widerruf bleibt Fehler; bereits zugelassene native Daten nicht rückholbar. APPSRC_REJECT mit Nachprüfzeit, Metriken appsrc_retry_recovered und appsrc_retry_max_ns. Unit-Tests mit künstlicher Uhr, keine native Belastung nachgewiesen.
- Android Alpha 23, beide Endpunkte aktualisieren, kein ALPN-/IPC-/PKI-Wechsel. Erst P01/P02 Regression, danach P03 ohne Anruf wiederholen, P10 separat. Auswertung: ice_recheck_started/validated/media_resumed, Warnung/Erholung, Frische-Snapshot, IDR-Rate und Retry-Metriken. P04 zurückgestellt. P06–P09 offen. Keine Garantie, dass tatsächliche Medien-/Netzwerkausfälle dadurch behoben werden. Physische Hörbarkeit/AV-Sync/Alarmierung nicht nachgewiesen.


## Alpha 23 Startregression / Alpha 24 Korrektur

P01 Alpha 23 (Build e868324, babycam-D10c.6kIJnB2o.log / babycam-medien-1797254356531.txt): FIRST_MEDIA_TIMEOUT nach 8,110 s ab READY, keine Medienmessung. Pi 189 Video-AUs/392 Opus-Pushes, Android 186 empfangene/176 dekodierte Frames, 0 Video-Sink-Callbacks, 388 Audio-RTP-Pakete, keine verdeckten Samples. ICE/DTLS verbunden, Pair succeeded, 7/7 Requests/Responses, keine Nachprüfung. Pi SIGNALING_EOF, alle Ressourcen/Worker/Pipeline und Android Peer/Factory/Renderer bestätigt, Cleanup 0,885 s. 16 Schlüsselbilder bei 189 AUs bestätigen nominales Laborintervall 12; keine Kapazitätsnachprüfung/Abweisung. P01 fehlgeschlagen, P02/P03 nicht erneut bestanden; Alpha-23-Erholungsmechanismen weiterhin nicht praktisch ausgelöst.

Alpha 24: Regression plausibel durch zweite PeerConnection.getReceivers()-Abfrage für Audio-Gain in Alpha 23 (vorherige Receiver-/Track-Wrapper können dadurch freigegeben werden; native Dekodierung läuft weiter, Video-Sink bleibt ohne Callbacks). Beide Tracks in einem Snapshot je Verbindungsversuch ermitteln, Audio-Track daraus für ICE-Nachprüfung halten, Video-Sink vor Peer-Cleanup entfernen; keine zweite Abfrage oder eigene Track-Dispose-Operation. Erst nach bestätigtem Peer-/Factory-Cleanup für neuen Versuch zurücksetzen. Diagnose receiver_tracks_bound video=1 audio=1. Unit-Tests mit Modell einer invalidierenden Receiver-Abfrage, doppelter Abfrage, fehlendem Audio und neuem Peer nach Cleanup; nativer Sink-Fortschritt noch am Gerät zu prüfen. Nur Android-Code geändert; Alpha-23-Kinderclient bleibt kompatibel, keine Änderungen an Protokoll, Fristen, Schlüsselbildintervall, Freigabe, Rückstau oder Nachprüfung. Android auf Alpha 24 aktualisieren, P01 wiederholen, danach P02/P03/P10 nach bisherigem Plan. CI/Hardware-Abnahme offen.


## Alpha 24 Gerätebefunde / Alpha 25 Stabilisierung der ALSA-Aufnahme

Sechs Alpha-24-Versuche: P01 15s (JCCZLWKN, K8eO0ZxO, ixZkZsp0, jLfv27r4), P02 60s (sV8mGpJF), P03 600s (k7VGmEXn). Vier Fehler mit identischem primärem Audioquellfehler alsa_read_32 (EPIPE/XRUN) nach 0,754 / 3,557 / 0,652 / 0,662 s Medienfreigabe. Kein appsrc-Überlauf/Retry. Android danach PAIR_NOT_SUCCEEDED oder VIDEO_FRAME_STALE. K8eO0ZxO: 65 dekodierte/Sink-Frames, Frühwarnung t=12,096 s, Wächter t=12,592 s, erster Frame-Alter 1017 ms. Alpha-23-Nachprüfung bei ausbleibender Antwort nach ungefähr 1s beendet. Cleanup bei allen Versuchen bestätigt, Quellfehler erhalten. P01 jLfv27r4 erfolgreich, Android 24,9fps/47931 Samples/s, 392 rohe Sink-Callbacks, 150 Renderer-Bestätigungen; Pi 402/821 Pushes, 34 IDR, 16,593 s Medienfreigabe, Exit 0. P02 sV8mGpJF erfolgreich, Android 25,0fps/47998 Samples/s, 588 Renderer-Bestätigungen, 0 RTP-Verluste, 3877 verdeckte Samples; Pi 1517/3051 Pushes, 127 IDR, 61,218 s Medienfreigabe, CPU 124,71% eines Kerns, RSS max abgetastet 99524 KiB, Temperatur max 47,774°C, Exit 0. Video-Sink-Korrektur auf Zielhardware bestätigt; P01/P02 jeweils mindestens einmal bestanden, Startstabilität nicht bestanden; P03 offen, P04 zurückgestellt. Erfolgreiche ICE-/Rückstau-Erholung weiterhin nicht beobachtet.

Alpha 25 (Kinderclient-Laborrevision, Android bleibt Alpha 24):
- ALSA-Puffer im D10c-Sender standardmäßig 160 statt 80 ms (7680 statt 3840 Frames bei 48 kHz), Periode weiterhin 960 Frames/20 ms; S32_LE Stereo und Mono-Konvertierung unverändert. Wrapper akzeptiert --buffer-ms 80|160|240 und --seconds in beliebiger Reihenfolge nach optionalem Interface; exakte native Geometrie muss bestätigt werden, kein stiller Fallback. Andere Capture-/Produktpfade behalten ihre Defaults.
- Nach authentifiziertem READY wird Opus weiterhin parallel initialisiert, ALSA startet erst nach erster erfolgreich an Video-appsrc übergebener AU. Damit keine laufende ALSA-Aufnahme während Kamera-/H.264-Initialisierung. Kein Mikrofon vor READY, keine Vorabaufnahme, unveränderte Zeitbasis/7-s-Quellstartfrist/500-ms-Frische/Lease. Wartepfad prüft STOP, RTP-Gate und absolute Startfrist; bei Fehler kein automatischer Neustart. Erste Video-AU am Sender ist kein Nachweis des Empfängers. Audio-/Videostartversatz und physische AV-Sync erneut prüfen.
- Zusätzliche skalare capture_diagnostics im Audio-Metrikobjekt: gewünschter Puffer, bestätigte Framekapazität, gelesene Blöcke, max. Startabstand und Leerlauf zwischen ALSA-Reads, nach dem Read beobachtete Ringbelegung (kein wahrer Peak), XRUN-Zahl, erster Readfehler/seit letztem Erfolg sowie Dauer/Anzahl und erstes Ende der Stufen Kamera-/Encoder-/Opus-/ALSA-Start, Video-Startwartezeit, ALSA-Read, AudioHealth, Opus-Push/Pull, Handoff und native appsrc-Übergabe. Zeitmessungen umfassen Scheduling und Aufrufdauer, keine isolierte Encoder-Rechenzeit. Keine zusätzliche ALSA-Abfrage, keine Medienmitschnitte. EPIPE aus Read/Wait/htimestamp und expliziter XRUN-Status bleiben fatal; keine Recovery, keine Zeitstempel-Neuerfindung. Offline-Summary übernimmt optionale Messwerte rückwärtskompatibel.
- Tests: deterministische Uhr für Readabstand/Fehler/Stage-Metrik, XRUN-Klassifikation, Startwartezeit/STOP/Widerruf/Deadline, Audio-Worker ohne ALSA bei STOP und Cleanup bei echtem simuliertem Readfehler. CI und native Bestätigung offen. Kein separater Aufnahme-Thread in dieser Revision; falls weiterhin XRUN trotz 160/240 ms und entzerrtem Start, nach Messwerten gezielt einen begrenzten PCM-Handoff entwickeln.
- Test P01a Startstabilität: mindestens zehn aufeinanderfolgende 15-s-Sitzungen mit Standardpuffer 160 ms, jedes Mal vollständige Logs und neuer expliziter Start. Soll: 10/10 technisch erfolgreich, kein XRUN/Frische-/ICE-Fehler, vollständiger Cleanup. Bei erneutem XRUN Messwerte sichern, danach kontrollierter Vergleich 240 ms; 80 ms als optionaler Vergleich, nicht als Produktionsvorgabe. Danach P02 und P03 wiederholen; P10 separat. Keine statistische Dauerbetriebsfreigabe aus zehn Tests. Android Alpha 24 weiterverwenden; Kinderclient aktualisieren. Kein ALPN-/IPC-/PKI-Wechsel.

Beispiel:
```bash
bash scripts/test_android_real.sh --confirm-real-media \
  "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP" \
  hw:CARD=adau7002,DEV=0 --seconds 15 --buffer-ms 160
```
