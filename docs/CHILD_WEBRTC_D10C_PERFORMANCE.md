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
