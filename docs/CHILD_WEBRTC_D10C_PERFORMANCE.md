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


## Alpha 25 Gerätevalidierung / Alpha 26 Opus-Diagnose

- Alpha 25 (Android weiterhin Alpha 24): erster 15-s-Lauf erqkXwrA nach 0,903 s Medienfreigabe mit OpusPipelineError abgebrochen, vier ALSA-Reads, vier Opus-Push-Aufrufe, drei Pull-Aufrufe (auch Fehlversuche gezählt), 5 Video-AUs/0 Opus-Übergaben. Kein XRUN, ALSA 7680 Frames bestätigt, Restfüllung max. abgetastet 970, Cleanup aller Ressourcen und Pipeline bestätigt (0,759 s), Exit 1. Kein Android-Log. Genaue Opus-Ursache nicht nachweisbar.
- Danach laut Nutzer zehn erfolgreiche 15-s-Läufe, letzter vollständig belegt (OcMhudug, Android 1797276134555), danach P02 cYJbNiHJ und P03 m7VqKfvw jeweils bestanden (Android 1797276296785 / 1797276967185). Jeweils 160 ms ALSA, 0 XRUNs in vorliegenden Logs; 15/60/600 s Android 24,9/25,0/25,0 FPS und 48016/48023/48001 Samples/s. 600-s-Test: sieben erfolgreiche ICE-Nachprüfungen, vorübergehende Video-Frühwarnung mit Erholung, keine dauerhafte Unterbrechung; 24 gemeldete Audio-RTP-Verluste, 31992 verdeckte Samples, kein gemeldeter Video-RTP-Verlust. Kein Nachweis physischer Hörbarkeit/AV-Sync. P01a gemäß Nutzerbericht 10/10; nur letzter Kurzlauf separat vollständig protokolliert. P02/P03 technisch bestanden; P04 offen.
- Kaltstart nach Raspberry-Pi-Neustart (YS4rcVHu / Android 1797277323168): 15 s bestanden, 16,576 s Medienfreigabe, 402 Video-AUs/797 Opus-Pushes, 798 PCM-Reads, 34 IDR, 0 XRUNs, max. Read-Startabstand 50,589 ms, max. Pause 16,912 ms, Restfüllung nach Read max. abgetastet 1012/7680 Frames. Android 25,0 FPS/47991 Samples/s, 0 gemeldete RTP-Verluste, 1118 verdeckte Samples, DONE; alle Cleanups bestätigt (Pi 0,875 s), Exit 0. Insgesamt 13 erfolgreiche Sitzungen in Folge laut Nutzerbericht nach dem ersten Fehler, keine statistische Zuverlässigkeitsfreigabe.
- Alpha 26 nur Kinderclient-Labor: Opus-Fehlercodes aus OpusPipelineError statt bloßem Klassennamen; feste Kategorien initialization/capacity/pcm/flow/bus/format/cleanup/unknown; nur erlaubte numerische Details und bekannte Bus-Domain/Factory. D10c OPUS_FAILURE vor optionaler Queue-Abfrage, D10c OPUS_QUEUE nach Widerruf im Besitzerthread; exakter Appsrc-Füllstand bei opus_appsrc_full stammt aus Fehlerdetails, weitere Belegung ist nicht atomare Momentaufnahme nach Fehler. Keine unbekannten Rohtexte/Medieninhalte. Separate erste Fehler- und Cleanup-Fehlerdaten. Opus-Metriken zählen erfolgreiche PCM-Pushes, erfolgreich ausgelesene kodierte Pakete (nicht alle intern erzeugten Pakete), leere Pulls, erstes ausgelesenes Paket und vorhandene abgetastete Queue-Maxima; periodisch spätestens beim nächsten Opus-Aufruf nach 1s, final nach Close. Keine zusätzlichen nativen Abfragen im Normalbetrieb, keine Pipeline-/Puffer-/Zeitstempeländerung; ältere Logs weiter auswertbar. Unit-Tests mit simulierten Fehlern, Widerruf vor Diagnose, getrenntem Cleanup und optional nicht verfügbaren Queue-Werten. CI und Geräteprüfung offen. Android Alpha 24 unverändert. Nach Merge Kinderclient aktualisieren, kurzer Regressionstest, anschließend P04 mit 160 ms. P06–P10 sowie physische Latenz/AV-Sync noch offen.


## Alpha 26 P04 / Alpha 27 Netzwerk- und Transportdiagnose

Zwei P04-Dauertests mit unbeeinflusstem Smartphone in der Labor-App: Abbruch nach rund 1260 bzw. 985 s, Android VIDEO_FRAME_STALE. Pi beim ersten REAL_HEARTBEAT_TIMEOUT, beim zweiten SIGNALING_EOF. ICE-Nachprüfungen 8/9 bzw. 6/6 erfolgreich; beim zweiten Abbruch keine aktive Nachprüfung, letzte Paarprüfung succeeded, RTT 6 ms, 396/396 STUN-Anfragen/-Antworten. Keine ALSA-/Opus-/Quellfehler, Cleanup bestätigt. Ursache offen: WLAN, WebRTC-Transport, RTP-Empfang/Assemblierung oder Dekodierung; kein Beweis eines WLAN-Ausfalls. P04 nicht bestanden.

Alpha 27 (Kinderclient und Android 0.1.0-alpha.27): rein diagnostische Erweiterung. Pi WLAN-Worker mit optionalem iw link/station dump (je 400 ms Timeout), RSSI/Frequenz/Bitrate/Retry/Fehler/Beacon-Loss, AP-Wechsel nur intern vergleichen, Statuswechsel abgetastet; optionaler passiver iw event-Monitor für Verbindungs-/Roam-/Kanalereignisse, ohne Scan. Hilfsprozesse werden nach dem Medien-Cleanup begrenzt beendet; Verfügbarkeit und Vollständigkeit sind treiberabhängig. Linux TCP_INFO auf Signaling-Socket, RTP-Gate-Zähler, Lebenszeichenempfang, asynchrones webrtcbin get-stats (höchstens eine ausstehende Promise, kein Warten; fehlende Werte null). Whitelist für outbound/remote-inbound RTP, Transport/Kandidatenpaar, Codec-Zuordnung soweit verfügbar. D10c NETWORK_TAIL nach Cleanup, eingefroren beim Widerruf, letzte 30 s und maximal 256 Zeilen. Native Stats sind keine Paketmitschnitte/kein physischer Versandnachweis. Android nutzt vorhandene RTCStats (kein zusätzlicher getStats-Aufruf), zählt RTP/Bytes/empfangene und dekodierte Frames, Sink, Jitterbuffer, Decode/Assembly/RTCP-Zähler, Paar- und Heartbeat-Zeitreihe; passiver Callback des ausgewählten WLAN-Netzes und separater WifiInfo-Worker (ungefähr 1s). ACCESS_WIFI_STATE normal, keine Standortberechtigung; AP-ID kann redigiert sein, Android-WLAN-Retry-Zähler nicht verfügbar. Ring 30 s/max. 384 Zeilen; bei sehr hoher Ereignisdichte kann das Zeitfenster kürzer werden. Keine IP/MAC/SSID/Stats-ID/Rohdaten im Export. Keine neuen Netzwerkpakete durch die WLAN-Diagnose; native Stats können geringe Zusatzlast verursachen. Sicherheitsprüfungen, 1s ICE-Recheck, Frische, Lease, Heartbeat, Medienprofil/ALPN, Audio/Video-Parameter unverändert. Kein Reconnect in dieser Revision. Unit-Tests für Ring, Redigierung, TCP-ABI, Stats-Zuordnung und ausstehende Promise; CI und native Prüfung offen. Nach Merge beide Clients aktualisieren, P01 und P04 wiederholen. Optional AP-seitiges Ereignisprotokoll zeitlich zuordnen; keine unbefugte Datenerhebung.


## Alpha 28 – Automatische authentifizierte Wiederverbindung (D10c-Labor)

Ergänzung zu Alpha 27 im selben PR. Neue Sitzungen statt Wiederbelebung der alten PeerConnection: nach einem echten Medien-/Transportverlust bleibt die Vorschau gesperrt; alte TLS-Verbindung, Peer/Factory, Renderer/EGL, Gate/Lease und Quellen werden widerrufen bzw. vollständig bereinigt. Android prüft je Versuch direkte WLAN-Route, neue TLS-1.3-mTLS-Sitzung, unveränderte gespeicherte Client-/CA-/Serveridentität einschließlich Server-Pin, ALPN, SDP, frisches Host-ICE-Paar und DTLS. Pi erzeugt je TCP-Verbindung neuen TLS-Kontext (keine Wiederaufnahme), prüft IP, Allowlist und exakt dieselbe Client-ID/SPKI wie im ersten Versuch, erst danach neue native Pipeline. Neues READY und neue frische Medienprüfung sind zwingend; keine alten Buffer/ICE-Schlüssel/Frischewächter übernehmen. Native Cleanup-Fehler, Zertifikats-/Pin-/Identitätsfehler, unzulässige SDP/Routenprofile, Quell- und RTP-Gate-Fehler führen nicht zu einer senderseitigen Recovery. Kein Fallback auf unsichere Protokolle, TURN, andere Geräte oder geänderte IP-Adressen.

Android höchstens drei Wiederholungen pro explizitem Test (4/5/10 s Backoff), nur nach zuvor bestätigter Medienphase. Neue Versuche bis max. 60 s ab Erkennung/Planung einer Störung und innerhalb der ursprünglichen Gesamt-/Messfrist (mindestens 2 s Restmessung erforderlich). Pi nach zulässigem Transportfehler und bestätigtem Cleanup sequentielles Accept, maximal drei neue Verbindungsversuche, bis 60 s Wartebudget pro Störung; bestehende äußere Runner-Frist bleibt. Heartbeat-/ICE-/Medienfrischegrenzen unverändert. Activity-Pause/Dialog-Schließen/Benutzer-STOP sperren alle weiteren Versuche, kein Hintergrunddienst. Sichtbare Warnung "Verbindung verloren – keine Überwachung" bis neue geprüfte Liveframes; kein neuer akustischer Alarm in dieser Laborrevision. Sender kann einen unbeabsichtigten EOF nicht von einem verlassenen Dialog unterscheiden; nach dessen Cleanup bleibt höchstens das begrenzte Accept-Fenster offen, keine Medien ohne neue Authentifizierung/READY.

Neuer ALPN babycam-real-media-lab/3, ausschließlich für beide aktualisierten Clients; kein /2-Fallback, keine neue Provisionierung erforderlich. Synthetischer A3b/A3c-Modus unverändert. Sitzungsmarker D10c SESSION attempt=N im Pi-Log, Android exportiert getrennte vollständige Sitzungsberichte bei Retry. Offline-Summary wertet jede Sitzung separat aus. Erfolgreicher STOP/DONE nach Wiederverbindung: Pi Exit 3 und RECONNECT_COMPLETE, Android "Test mit Unterbrechung beendet"; P04 bleibt nicht unterbrechungsfrei bestanden. Exit 0 weiterhin normaler Abschluss ohne Retry. Keine automatische Verlängerung der ursprünglichen Messdauer. Das Labor bleibt beaufsichtigt und ohne Kind.

Tests (implementiert, CI/Gerät offen): Identitätsbindung, Retrylimit, Frist ohne Verlängerung, STOP-Sperre, Zertifikats-/Protokoll-/Cleanup-Fehler nicht wiederholbar, getrennte Auswertung. P01 normaler 15-s-Test, dann P07a 60-s- oder 600-s-Test: AP-seitig nur Smartphone für einige Sekunden vom WLAN trennen (App geöffnet lassen), Verlustanzeige, alter Gate-Cleanup, neuer mTLS/ALPN/Pin/ICE/DTLS/READY, frische Bild-/Tonwiedergabe und STOP/DONE prüfen; Unterbrechungsdauer extern messen. P07b längere Unterbrechung bis Retry-/Fristlimit, kein Livebild, kein Quellbetrieb nach Widerruf. P07c STOP oder App-Wechsel während Wartephase, keine weitere Verbindungsaufnahme. P07d falsche Client-/Serveridentität im isolierten Labor ablehnen, keine neue Medienfreigabe. Danach P04, unterbrechungsfrei und mit Recovery getrennt bewerten. Produkt-Reconnect (D10d/e, Hintergrundüberwachung, Discovery/DHCP-Wechsel und Alarmierung) bleibt offen.


## Runtime: CPU-Zeit pro Thread und beobachtete Kernzuordnung (16.12.2026)

Option `--trace-cpu-threads` für `child-client/scripts/test_android_runtime.sh`.
Nur nach authentifizierter Laborsitzung, standardmäßig aus. Separater Samplerprozess
liest standardmäßig alle 100 ms `/proc/<pid>/task/<tid>/stat`, optional `schedstat` und
systemweite Einzelkernzähler aus `/proc/stat`. Keine Änderung von CPU-Affinität,
Priorität, Medienprofil, Gate, Frischegrenzen oder Wiederverbindungsverhalten.
Kein Root, keine zusätzlichen Pakete. Keine Medieninhalte.

Im selben Runner-Log: `v5_thread_cpu_start` (Spaltenschema), `v5_thread_cpu_samples`
(jeweils bis zu zehn Stichproben), `v5_thread_cpu_names` (Python-Namen/TIDs bei
Änderungen), `v5_thread_cpu_end` (Vollständigkeit und Sampler-CPU-Zeit).
Thread-Identität: TID + Startticks; CPU-Zeit kumulativ und Differenz zur vorherigen
Stichprobe, bevorzugt schedstat in ns, sonst stat mit Tickauflösung.
Scheduler-Wartezeit nur bei nachweislich aktivem sched_schedstats, sonst null.
Neue oder beendete Threads, Quellenwechsel, Zählerrückgänge und unvollständige
Stichproben werden nicht als null CPU-Last interpretiert. `last_cpu` ist der
zuletzt vom Kernel gemeldete Kern zum Abtastzeitpunkt, keine lückenlose
Migrationsaufzeichnung oder Zuordnung der gesamten CPU-Zeit zu diesem Kern.
Einzelkernlast aus systemweiten Tickdifferenzen (busy inklusive steal,
iowait getrennt), bei kurzen Intervallen nur grob aufgelöst.
Thread-CPU-Prozent = 100 * cpu_delta_ns / interval_ns, mit Abtastunschärfe.
Sampler-CPU-Zeit, collection_ns, fehlende/ausgelassene Tasks und Stichprobenabstand
erlauben die Bewertung des Diagnoseaufwands. Maximal 6000 Stichproben und
256 Tasks pro Stichprobe; Diagnosefehler getrennt vom Medienresultat.
Bei zusätzlichem `--trace-fragments`: Zeitbasis
`rtp_fragments.trace_start_monotonic_ns + timeline[*].after_trace_start_ns`
zur Zuordnung von CPU-Stichproben zu Mikrofon-, Opus-, RTP- und Fehlerphasen.

Hardwarevergleich: bisherigen fehlerhaften 15-s-Aufruf unverändert wiederholen,
nur `--trace-cpu-threads` ergänzen. Danach bei Bedarf gleicher Aufruf ohne
`--trace-fragments`, um deren Messaufwand abzuschätzen. Einzelkern-Auslastung,
CPU-Zeit je TID, beobachtete Kernwechsel und Scheduler-Wartezeit vor dem
ersten Kapazitätsfehler vergleichen. Historischer Stand vor dem Affinitätstest;
Entscheidung erst nach Auswertung. Unit-Tests ergänzt, Pi-Hardwaretest offen.

## D10c – Testplan für CPU-Last und Kernbindung (17.12.2026)

Im Lauf qS8em7Uz brauchte der Sampler 276 ms CPU in einem 409-ms-Fenster.
Das ist eine mögliche Störgröße. Die erste Blockade lag bei 354 ms, vor dem
Opus-Start. CPU 1 war kurz ausgelastet. Eine Ursache ist damit nicht belegt.

Im aktualisierten child-client als Laborbenutzer mit bisheriger PKI und PHONE_IP
ausführen. Keine weiteren Kamerabesitzer. Android Alpha 28, D10c, 15 s, hörbare
Lautstärke, beaufsichtigt ohne Kind. Szene, WLAN, Stromversorgung, Temperatur und
Audioumgebung vergleichbar halten. Vor jedem Neustart Cleanup kontrollieren.
Pro Aufruf eine Android-Sitzung starten und beide Logs samt Variantenname sichern.

```bash
run_babycam_cpu_test() {
  bash scripts/test_android_runtime.sh --confirm-real-media \
    "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP" \
    --seconds 15 --lab-no-motion --lab-no-vox --lab-reference-start \
    --trace-fragments "$@"
}
# A – Kontrolllauf
run_babycam_cpu_test
# B – neuer Standard
run_babycam_cpu_test --trace-cpu-threads --cpu-interval-ms 100
# C – geringere Messfrequenz
run_babycam_cpu_test --trace-cpu-threads --cpu-interval-ms 200
# D – nur der GStreamer-Thread am Video-RTP-Pad
run_babycam_cpu_test --worker-affinity video-rtp=2
# E – getrennte RTP-Pfade
run_babycam_cpu_test --worker-affinity video-rtp=2,audio-rtp=3
# F – zusätzlich Python-Transportworker
run_babycam_cpu_test --worker-affinity video-rtp=2,audio-rtp=3,video=0,audio=1
```

1. A/B/C jeweils dreimal in wechselnder Reihenfolge (ABC, BCA, CAB).
   Samplerlast aus Differenzen von sampler_cpu_ns und monotonic_ns bestimmen.
   Intervall, collection_ns, missing_tasks und omitted_tasks kontrollieren.
   Zielwert unter 10 % eines Kerns im Livefenster, kein systematisch früherer
   Fehler gegenüber A. Bei weniger als drei Intervallen keine belastbare
   Einzelkernaussage. Bei hoher Messlast die Leistungsentscheidung ohne Sampler
   treffen. Optional 40 ms zum Vergleich mit dem alten Sampler.
2. A/D/E/F zunächst je dreimal ohne Sampler abwechseln. Die CPU-Nummern sind
   Versuchsparameter. Bei auffälligem CPU 2 den Versuch D auf CPU 3 wiederholen.
   Danach A und beste Variante mit gleicher verträglicher Messfrequenz prüfen.
   v5_affinity_applied und abschließendes requested/applied je Rolle abgleichen.
   Fehlende Rollen als ungetestet werten. RTP-Bindung gilt ab erstem Pad-Aufruf
   einschließlich Vorlauf, auch für weitere Arbeit desselben Threads. Kinder
   können die Maske erben. Der einmalige Runner beendet sich nach dem Test.
   Kein exklusiver Kern, keine Bindung von Core, Kamera, ALSA oder Opus-Encoder.
3. Pro Lauf Erfolg, Fehlergrund, Zeit bis erster Kapazitätsblockade und Fehler,
   AU-Index, IDR-Fragmentdauer, Capture/RTP-Alter, beide RTP-Starts, Android-
   Frames, Audiofortschritt, Verluste und Cleanup notieren. Kernlast aus
   summierten busy/(busy+idle+iowait)-Ticks, Threadlast aus CPU-Deltas je TID
   und Startzeit. sampler_last_cpu und last_cpu sind Stichproben. Bei
   deaktivierten schedstats bleibt die Wartezeit unbekannt.
4. Erfolgsquote zuerst, dann Median und Spannweite vergleichbarer Phasen.
   Erfolgreiche Läufe separat zählen, keine erfundene Fehlerzeit. Nur bei
   reproduzierbarer Verbesserung und beidseitigem Medienfortschritt weiter.
   Kandidat und A je fünfmal 15 s, danach bei stabilen Kurztests je dreimal
   60 s (Funktion und App auf 60 s stellen). Abschließend ohne Trace-Optionen
   und mit Motion/VOX unter gleichen Bedingungen gegen freie Verteilung prüfen.
   Erforderlich sind kontinuierliche Bild- und Tonübertragung, kein Output-Fault,
   DONE, Exit 0 und vollständiges Cleanup. Sonst freie Verteilung beibehalten.
   Keine Lockerung von Sicherheits-, Frische- oder Puffergrenzen.

Intervall 40–1000 ms nur mit --trace-cpu-threads. Affinität ist unabhängig
davon optional. Die vier Rollen akzeptieren jeweils eine erlaubte CPU.
Hardwarewirkung und Eignung für den Dauerbetrieb bleiben offen.

## Native Push-Dauer (17.12.2026)

A/D/E/F jeweils einmal mit freier bzw. bestätigter Kernbindung: erster
Kapazitätsengpass nach 611/549/653/631 ms, runtime_appsrc_full nach
644/649/686/718 ms. D konnte die erste Blockade überwinden. Kein stabiler
15-s-Lauf, keine Änderung der Standardaffinität.

Optionaler einmaliger Linux-Labortest mit Systemcompiler cc (C11, glibc,
GStreamer 1.0, GLib und GObject als vorhandene Laufzeitbibliotheken).
Die Hilfsbibliothek wird lokal im privaten temporären Verzeichnis gebaut
und nach dem Test entfernt. Keine Installation oder Rechteerhöhung.
Synthetische Prüfung mit drei Puffern und 20 ms Verzögerung zuerst:

```bash
bash scripts/test_d10c_push.sh
bash scripts/test_android_runtime.sh --confirm-real-media \
  "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP" \
  --seconds 15 --lab-no-motion --lab-no-vox --lab-reference-start \
  --trace-fragments --trace-native-push
```

Android Alpha 28, 15 s, ohne Kind. Kontrolllauf ohne --trace-native-push.
Keine zusätzliche CPU-Abfrage oder Affinität. Beide Logs je Versuch sichern.
Tracer nach Authentifizierung für die Prozesslaufzeit, maximal 4096 Einträge
im RAM. Keine Medieninhalte, Adressen, RTP-Header oder PTS. Ausgabe erst
nach Rückkehr aus dem Runtime-Test. Bei hartem Timeout kann der Bericht fehlen.

v5_push enthält Stufe, Linux-TID, Operation (0 Push, 1 Push-Liste,
2 Chain am peer, 3 Chain-Liste am peer), monotonen Start in ns, Wandzeit
und Thread-CPU-Zeit in ns, GstFlowReturn (0 OK). v5_push_end prüfen:
errors und overflow null, complete gleich total, erwartete Stufen vorhanden.
Fehlende Hooks oder Stufen sind keine Nullmessung. Nur abgeschlossene Aufrufe.
Zeitnull = trace_start_monotonic_ns plus first_video_submit.after_trace_start_ns.
Prime und Cleanup separat auswerten. Je Thread geschachtelte Intervalle
anhand von Start und Ende zuordnen, niemals inklusive Zeiten addieren.
video_encoded umfasst den synchronen Weg nach appsrc, video_rtp enthält
Gate und Downstream. peer-Chain beginnt im nachfolgenden Eingangsweg.
Vergleich mit verschachtelter peer-Zeit grenzt Kosten vor dem Eingang ein.
Fehlende peer-Chain bei verworfenen Paketen ist erwartbar. Wandzeit minus
Thread-CPU (auf null begrenzen) schätzt Zeit ohne eigene CPU-Ausführung,
einschließlich Scheduling, Lock-/GIL-Warten und synchroner I/O. Kein Beleg
für einen konkreten Lock oder abgeschlossenen Netzversand. Asynchrone
Warteschlangen und blockierte Aufrufe ohne Rückkehr bleiben separat zu prüfen.
Native Hooks erhöhen die Last. GStreamer-ABI und Wirkung auf dem Pi offen.

## D10c – Native RTP-Freigabe N1 bis N3

Nur authentifizierter Referenzstart im Labor ohne Kind. Python steuert weiterhin
Sitzung, IPC und Übergabe an appsrc. Keine Änderung der Codecs oder der Gegenstelle.

- N1 (shadow) vergleicht die Entscheidungen von C und Python am gleichen Pad.
  Nur gemeinsame Zustimmung lässt Live-Daten passieren. Vergleich kostet zusätzliche Zeit.
- N2 hält in beiden C-Modi je Spur die letzten 128 PTS mit Aufnahmezeit,
  Epoche, Quelle und Generation. Verdrängte Einträge erlauben keine Freigabe.
- N3 (native) prüft Buffer und komplette Listen direkt in C ohne Python-Rückruf
  pro RTP-Ereignis. Bei python_rtp_metrics_available=false sind rtp_latency
  und rtp_first_rejection ungenutzt. Nullwerte belegen keine geringe Latenz.

Zusätzlich zur bisherigen Laborumgebung build-essential, cmake, pkg-config
und libgstreamer1.0-dev installieren. Das Skript baut und testet die Bibliothek
temporär. Aus child-client mit gesetzter PHONE_IP zunächst einzeln ausführen.

```bash
bash scripts/test_android_runtime.sh --confirm-real-media \
  "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP" \
  --seconds 15 --lab-no-motion --lab-no-vox --lab-reference-start \
  --rtp-gate shadow
```

Drei Starts prüfen. Je Spur müssen compared und admitted_buffer_events
positiv sein, mismatches und native_fault null. Bei Abweichung abbrechen.
Dann jeweils fünfmal python und native abwechselnd mit sonst gleichen Optionen
testen, anschließend 60 Sekunden. Bild und Ton durchgehend am Telefon prüfen.
Zeit bis zum ersten Bild, Aussetzer, Rückstau und Abbruchgrund je Lauf erfassen.
Für getrennte Messreihen --trace-native-push bzw. --trace-cpu-threads ergänzen.
CPU-Zeit je Sekunde und p95 der Push-Dauer bei gleicher Bildrate vergleichen.
Keine Fragmentdiagnose, Transportprofilierung oder feste Affinität in den C-Modi.
Widerruf und Verbindungsabbruch separat prüfen. Keine neuen Freigaben nach Sperre.

Softwarestand c286b17 bestand Python- und WebRTC-Labor-CI einschließlich
synthetischer GStreamer-Pads. Zielhardware, reale WebRTC-Verbindung und
Leistungsgewinn sind offen.

### N1.1 – Zeitvergleich im Shadow-Modus

A1 bis A3 vom 17.12.2026 ergaben jeweils einen Video-Mismatch (16).
Mit unverändertem Shadow-Befehl dreimal wiederholen. Unter rtp.shadow_diagnostic
steht je Spur die erste beobachtete Sperre mit Rohentscheidungen und Gründen.
pts_and_size_equal vergleicht die komplette geordnete PTS-Liste. delta_ns
misst den Abstand der monotonen Prüfzeitpunkte einschließlich Zwischenarbeit.
age_equal_at_reference vergleicht die Altersfreigaben beider ältester
Aufnahmezeiten zum C-Zeitpunkt. age_boundary_crossed erfordert identische
Aufnahmezeit und eine Überschreitung erst bei Python. Nur zusammen mit gleicher
Gruppe, c_allowed=true und python_reason=stale als Zeitversatz werten.
Fehlende Uhrproben bleiben null. Keine rückwirkende Rekonstruktion von IPC
oder Widerruf. Die echte Prüfung bleibt aktuell und sperrt bei Abweichung.

### N1.2 – Kapazitätssperre während der RTP-Prüfung

Bei den drei N1.1-Läufen meldete Python runtime_appsrc_full bei vier
Videoeinheiten. Alle drei Altersprüfungen lagen unter 500 ms. Der genaue
Sperrzeitpunkt war noch unbekannt.

Wie bei N1.1 dreimal im Shadow-Modus testen. Unter transport.video bzw.
transport.audio stehen first_capacity_block_ns, bei Abbruch capacity_block_ns
und capacity_failure_ns. Unter rtp stehen native_closed_ns und
capacity_close_kind. Alle Zeiten sind monoton in Nanosekunden auf dem Pi.
Der erste Widerruf bleibt auch nach dem Aufräumen erhalten. gate_version
zählt Öffnen und endgültiges Schließen. c_version und compare_version
bezeichnen die Zustände bei Prüfung und Vergleich.

Nur bei identischer Gruppe, C-Zustimmung, anschließendem Kapazitätswiderruf
derselben Spur und Python-Ablehnung wegen runtime_appsrc_full zählt
capacity_transitions statt mismatches. Auch hier wird nichts weitergeleitet.
Erwartete Reihenfolge bei diesem Fall, jeweils einschließlich Gleichheit

    c_check_ns <= native_closed_ns <= python_check_ns
    capacity_block_ns <= capacity_failure_ns <= native_closed_ns

Die Kapazitätsfeststellung kann bereits vor der C-Prüfung liegen.
Ein Abbruch bleibt ein fehlgeschlagener Stream. Bei ungeklärtem Fehler 16
oder einer unerwarteten Freigabe den nativen Versuch zurückstellen.
Nach erfolgreicher Einordnung im Labor mit --rtp-gate native wiederholen,
zunächst 15 Sekunden ohne Affinität. Vier Video-AUs und Fristen unverändert
lassen. Empfang, Abbruchgrund und Rückstau anhand beider Logs prüfen.

### N3.1 – C1, kontrollierter Android-STOP

B3 erreichte dreimal die volle Übertragungsdauer ohne Kapazitätsstau.
Zweimal trat bei empfangenem STOP runtime_appsrc_stale auf, einmal bei
Video und einmal bei Audio. Eine Überschneidung mit STOP ist plausibel.

Aus child-client fünf einzelne Laborläufe ohne Kind und ohne feste Affinität
mit der bisherigen Android-Konfiguration durchführen.

```bash
bash scripts/test_android_runtime.sh --confirm-real-media \
  "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP" \
  --seconds 15 --lab-no-motion --lab-no-vox --lab-reference-start \
  --rtp-gate native
```

Je Lauf beide Logs prüfen. Erwartet werden 15 s ohne Frischefehler,
stop_received, workers_joined und done wahr, shutdown.state STOPPED,
keine Medien- oder Workerfehler, native_fault 0 und Exitcode 0.
shutdown dokumentiert monotone Nanosekunden vom bestätigten STOP
(requested_ns) über die Rückkehr der Gate-Sperre (gate_closed_ns)
bis zum Join (joined_ns). worker_exit_ns nennt je Spur den Beginn des
Worker-Aufräumens. Dieser kann vor Rückkehr der Gate-Sperre liegen.
rtp.native_closed_ns ist der erste native Widerruf. STOPPED beschreibt
allein den Abschluss des Worker-Stopps. Bei Fehlern vor dem 60-s-Test
zuerst deren Ursache klären.

### N4 – A/B-Test auf dem Pi Zero 2 W

Im bisherigen Labor ohne Kind aus child-client ausführen. Für den neuen
Build zusätzlich libasound2-dev und libgstreamer-plugins-base1.0-dev
installieren. Das Testskript baut temporär mit BC_AUDIO=ON und führt
CTest aus. Für den Pi die Versionen mit pkg-config --modversion alsa
gstreamer-app-1.0 dokumentieren.

```bash
bash scripts/test_android_runtime.sh --confirm-real-media \
  "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP" \
  --seconds 15 --lab-no-motion --lab-no-vox --lab-reference-start \
  --rtp-gate native --native-audio
```

1. Drei 15-s-Starts plus STOP prüfen. v5_native_audio enabled=true,
   native_audio=true im Ergebnis und in opus_diagnostics prüfen.
   Beide Medien müssen ankommen. Mikrofon mit Testton unabhängig prüfen.
   Kein PCM-Überlauf, kein XRUN, native_fault=0, workers_joined und done wahr,
   Exit 0 sowie keine Android-Frischefehler. Bei Fehler zuerst beide Logs prüfen.
2. Je drei 60-s-Läufe abwechselnd mit und ohne --native-audio.
   Referenz ist das native RTP-Gate mit bisherigem Audio. CPU-Zeit pro
   Sekunde, PCM-Peak, Push-Abstände, Paketabstände, Verluste, Temperatur
   und STOP-Zeiten vergleichen. WLAN und Geräteposition konstant halten.
3. Getrennt mit --trace-cpu-threads --cpu-interval-ms 200 wiederholen.
   Anschließend VOX durch Entfernen von --lab-no-vox separat erproben.
   Widerruf unter Last und erzwungenen Quellfehler im Labor prüfen.
   Keine Affinitäts- oder Pufferänderung während des Vergleichs.
## 15.12.2026 – Alpha 28 Referenzstand und P09

[Alpha-28-Gerätebefunde](CHILD_WEBRTC_ALPHA28_RESULTS.md): PR #84 / Merge 8c03d860, CI bestanden; P01, P04 (3600 s ohne vollständigen Sitzungsneuaufbau, Exit 0, 23/23 ICE-Nachprüfungen, vier kurze Video-Frühwarnungen, kein Quellen-/Cleanup-Fehler), P07a–d (P07d gezielt falscher Client-Pin) und P01-Kontrolltest bestanden. Keine Produktfreigabe; P02/P03 frühere Revisionen. [P09/T19 Messaufbau und Auswertung](CHILD_WEBRTC_P09.md) vorbereitet: unabhängige externe Kamera/Ton, mindestens zehn Klackereignisse Anfang/Ende eines 600-s-Laufs, physische Video-/Audio-Latenz und AV-Versatz mit Unsicherheitsintervallen. Messung offen, P08/P10 offen. Keine Änderung an Medienlaufzeit, Android-APK, PKI oder Sicherheitsfristen; IPC-v5-Produktintegration und D10d/e offen.
