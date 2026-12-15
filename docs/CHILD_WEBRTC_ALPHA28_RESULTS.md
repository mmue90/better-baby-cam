# D10c – validierter Labor-Referenzstand Alpha 28

Stand 15.12.2026. PR #84 gemergt, Referenzcommit `8c03d860e40c9ac7d854a8708c20f85ddf0f3eb8`, Android 0.1.0-alpha.28 / SDK 37. Kinderclient-Laborrevision Alpha 28, Python-Paketversion unverändert. CI des Referenzcommits: Python #1094, WebRTC Lab #92, Android #211, Identity Update #114 und License/SBOM #132 erfolgreich. Keine Produktfreigabe. Die physische Bild-/Tonmessung ist getrennt offen.

## Prüfbedingungen

Pi Zero 2 W, IMX219, Hardware-H.264 1640×1232/25 FPS, IDR alle 12 Frames, Sollbitrate 3 Mbit/s, ALSA 48 kHz/20 ms/160 ms, Opus mono 32 kbit/s, direkter WLAN-Host-ICE/DTLS-SRTP-Pfad, mTLS und ALPN babycam-real-media-lab/3. Sichtbarer beaufsichtigter Labormodus, keine integrierte Aufzeichnung. Keine Änderung der Sicherheitsgrenzen gegenüber Alpha 28.

## Testmatrix (Gerätetests)

| Test | Ergebnis | Beleg / Einschränkung |
|---|---|---|
| P01 15 s | bestanden | Nutzerbericht und Kontrolltest unten |
| P02 60 s / P03 600 s | früher bestanden | Alpha 24/25; nicht als separate Alpha-28-Abnahme umdeuten |
| P04 3600 s | bestanden | dritte P04-Prüfung insgesamt, erste erfolgreiche Stunde; eine Sitzung, Exit 0 |
| P07a | bestanden | echte WLAN-Unterbrechung, neue mTLS/Pin/ICE/DTLS/READY, Livebild wieder bestätigt; Restmessung, Exit 3 |
| P07b | bestanden | längere Unterbrechung, drei Android-Versuche ausgeschöpft, Sender-Cleanup und begrenztes Accept-Fenster |
| P07c | bestanden | Benutzer beendet während Wartephase; kein neuer Verbindungsversuch, Sender nach Cleanup im begrenzten Accept-Fenster |
| P07d | bestanden (falscher Client-Pin) | temporäre nur im RAM veränderte Allowlist nach erster gültiger Sitzung; zweite TLS-Verbindung scheitert an Autorisierung (ValueError), keine neue Freigabe, Exit 1; App versucht noch einmal erfolglos |
| P01 nach P07d | bestanden | unveränderte PKI wieder erfolgreich, Exit 0 |
| P08 | offen | abweichende Profile |
| P09 | vorbereitet, Messung offen | [Messanleitung](CHILD_WEBRTC_P09.md) |
| P10 | offen | Telefonanrufvarianten |

P07a: Android initiale Medienmessung t=10,713 s, Verlust t=34,281 s, erster Retry ohne WLAN, zweiter t=43,688 s, mTLS t=43,819 s, READY t=49,132 s, Livebild t=50,689 s (16,408 s ab protokolliertem Verlust; 7,001 s ab zweitem Versuch), Testende t=72,095 s. Pi RECONNECT_COMPLETE retries=1, Exit 3. Unterschiedliche Zählweise der beiden Seiten (Android zählt auch Versuche ohne Route). Keine externe Messung des physischen Ausfalls oder der tatsächlichen Wiedergabe. P07d Android: WLAN-Verlustmeldung t=19,618 s, ROUTE_CHANGED t=19,777 s, Cleanup, Retry ohne WLAN, dann TLS erfolgreich, aber senderseitige Pin-Prüfung abgelehnt; anschließend noch ConnectException, keine Freigabe. Pi Heartbeat-Alter 5,001 s am Widerruf, Cleanup 0,898 s. Server-Pin-Fehler und andere grundsätzlich autorisierte Client-ID/SPKI als Wiederverbindungsidentität noch nicht praktisch geprüft. Authentifizierter Autorisierungsstatus und präziser Fehlercode für später vorgemerkt.

## P04 – 60 Minuten, 15.12.2026

Quellen: Nutzerbereitgestellte Diagnoseprotokolle (nicht ins öffentliche Repository übernehmen):
- Pi: `babycam-D10c.gjgkaGnZ.log`, SHA-256 `2d7ba0c71c7fdebbeff63df9c388178cf3c09f332c80f9dfd2c8b100056ca191`, Abschluss Zeilen 397–407.
- Android: `babycam-medien-1797349961534.txt`, SHA-256 `4422e7cc385fb7eb553e856fdbb18823a8c2ce7029bbc4287dfa2e545412959e`, Zeilen 1–13, 358–360, 424–428, 625–715.
- P07a: `babycam-medien-1797343185469.txt`, `babycam-D10c.tr2lg1l0.log`.
- P07d: `babycam-P07d.UZPJUrfM.log`; Kontrolltest `babycam-D10c.76V7Ak0G.log`. Frühere Testpaar-Auswertung im Projektchat.

| Kennzahl | Pi | Android |
|---|---:|---:|
| Medienfreigabe / Messprofil | 3601,246 s | 3600 s |
| Video | 90037 AU-Übergaben, 7504 IDR | 89924 dekodierte Frames, 89926 Sink-Zähler |
| Audio | 180032 WebRTC-appsrc-Pushes | 179949 RTP-Pakete, 172824000 Samples |
| Bitrate (Payload / Freigabedauer) | Video 2,500 Mbit/s, Audio 32,04 kbit/s | — |
| CPU | 126,16 % eines Kerns = 31,54 % von vier | 71,21 % eines Kerns (Differenz periodischer Zähler) |
| Speicher (abgetastetes Maximum) | RSS 101108 KiB = 98,74 MiB | PSS 312746 KiB = 305,42 MiB |
| SoC-Temperatur max. | 58,534 °C | — |
| Capture-bis-appsrc max. | Video 100,707 ms / Audio 90,368 ms | — |
| Medienfehler | 0 Quell-, Handoff-, Gate-, Opus-Fehler | kein finaler Frischefehler |
| Audioaufnahme | 180034 Reads/PCM-Pushes, 180032 ausgelesene Opus-Pakete, 0 XRUN | AudioTrack 1 Start/1 Stop, Fehler 0 |
| ALSA | 7680 Frames, höchste Restfüllung nach Read 2110 (27,47 % / 43,96 ms); max. Startabstand 74,857 ms, max. Pause 38,203 ms | — |
| appsrc obere abgetastete Grenze | Video 4/4, Audio 2/8, kein Reject oder Retry | — |
| Cleanup | 0,865 s, Ressourcen, Pipeline und WLAN-Worker bestätigt, Exit 0 | DONE t=3610,138 s, Renderer/EGL t=3610,528 s bestätigt |

Die gemessenen Sender- und Empfängerzähler haben unterschiedliche Zeitpunkte und Semantik; ihre Differenz ist keine Verlustmessung. CPU/RSS/Temperatur sind Prozess- bzw. SoC-Stichproben; kein Beweis thermischer Produktsicherheit oder allgemeiner Leckfreiheit. Audio-Opus-Appsrc-Maximum 1/2, Appsink-Füllstand nicht verfügbar. Senderseitiger RTP-Gate-Endstand 1021064 Video-/180032 Audio-Bufferereignisse, kein physischer Versandnachweis.

Android: 25,0 FPS/48000 Samples/s, 1020576 empfangene Video-RTP, 13 gemeldete Video-RTP-Verluste (0,00127 %), 75 Audio-RTP-Verluste (0,04166 %), 124778 verdeckte Samples (0,0722 %, zusammen 2,60 s, kein zusammenhängender Ausfall). RTT periodisch Median 7 ms/max. 101 ms. Letzte Paarprüfung gültig, 1439/1439 gesendete Requests/empfangene Responses; 0 beobachtete Paarwechsel, nativer selectedCandidatePairChanges=1. Kumulierte mittlere Jitterbuffer-Zeit Video 80,2 ms, Audio 158,8 ms; keine Ende-zu-Ende-Latenz oder AV-Sync. 35134 Renderer-Fortschrittsbestätigungen, nicht die Zahl tatsächlich sichtbarer Frames.

23/23 kontrollierte ICE-Nachprüfungen erfolgreich (Start bis media_resumed im Log 164–194 ms, Mittel rund 186 ms), kein vollständiger Reconnect. Vier Video-Frühwarnungen t=587,775 / 1389,466 / 2387,804 / 3189,653 s, Warnzeiten 109/314/210/213 ms, Summe 846 ms; nicht die vollständige Standbilddauer. Keine Verletzung der endgültigen Frischegrenze. Vier Fensterfokusverluste im Lauf (eins vor Medienmessung), keine protokollierte Activity-Pause mit Abbruch. Pi-WLAN-Tail: vier beobachtete AP-Wechsel, zwei abgetastete Statusübergänge; nur letzte 30 s detailliert, keine kausale Zuordnung zu ICE-/Videostörungen. Ursache der früheren P04-Abbrüche bleibt offen.

## Abgrenzung und nächste Schritte

Alpha 28 ist der validierte Referenzstand des direkten, einzelnen, beaufsichtigten WLAN-Laborpfads. Ein erfolgreicher Stundenlauf ist keine statistische Zuverlässigkeits- oder Produktfreigabe. Wiederverbindung gezielt P07a–d geprüft, nicht durch einen spontanen Ausfall im P04-Lauf. Physische Hörbarkeit, Bildlatenz, Tonlatenz, AV-Versatz und Alarm-Reaktionszeit nicht aus PTS, RTT oder Sink-Zählern ableiten. Kein integrierter Medienmitschnitt. P09 jetzt vorbereiten; P08/P10 bleiben offen. IPC-v5-Produktfreigabe, D10d Mehrclients, D10e Interop, Hintergrundbetrieb, Discovery bei IP-Wechsel und Produktalarmierung getrennt. Sicherheitsfristen, Medienparameter und PKI unverändert.
