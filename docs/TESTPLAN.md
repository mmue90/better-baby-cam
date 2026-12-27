# Testplan

[I4.6.12 – neuer Ablauf ab Installation von Android 0.2.8 und Kinderclient 0.2.1.dev3](I4612_TESTPLAN.md). Hier mit dem ersten Gerätedurchlauf beginnen.

[I4.6.12 – vollständiger Pi- und Android-Test mit Befehlen, Kurzprüfung, Fehlerfällen und Rückbau](I46_TESTPLAN.md). Hardwareabnahme offen.

[I4.5 – Integrierter Ablauf, Tests A bis L und Rückbau](I45_TESTPLAN.md). I4.5.1 separat bestanden. Gesamtprüfung offen.

Für die A/V-Synchronität im D10c-Labor gilt der [AV1-Messplan](AV1.md). Der Hardwaretest steht aus.

Vollständige Abnahmetests offen; Teilnachweise siehe Laborprotokolle. Zielwerte sind vorgeschlagen, soweit nicht verbindlich in REQUIREMENTS.md.

  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  ID                Bezug             Test                                               Erwartung
  ----------------- ----------------- -------------------------------------------------- --------------------------------------------------------------------------------------
  T01               R01/R02           Gewähltes Kamerabildfeld, H.264 und Opus                             Bildfeld, Auflösung, FPS und Audio am Empfänger messen

  T02               R03               Internet trennen                                   LAN vollständig funktionsfähig; kein externer Verkehr in LOCAL_ONLY

  T03               R04               Client Isolation aktivieren                        Relay-Verbindung mit eingerichtetem Server

  T04               R05               Router entfernen                                   Direkt-AP funktioniert

  T05               R06/R07           Fremdclient, Replay, SDP-Manipulation              Alle abweisen; kein Medienzugriff

  T06               R08               WLAN trennen                                       Warnung ≤4 s, Alarm ≤6 s ab letztem gültigen Heartbeat

  T07               R09/R10           Bewegung und Ton einzeln auslösen                  Beide Medien starten; Ziel \<1 s bei bestehender Sitzung

  T08               R10/R18           Ruhezustand und Nachlauf                           Keine Medien-RTP-Nutzdaten im Leerlauf; keine Aufzeichnung

  T09               R11               Lux-Schwellen überschreiten                        Hysterese und Verzögerung korrekt; kein falsches Bewegungsereignis durch Umschaltung

  T10               R12               Nachtbetrieb mit definiertem Ereignisprofil        ≥8 h Ziel; Profil und Messwerte protokollieren

  T11               R13               USB-C unter Last an-/abstecken                     Kein Neustart oder Verbindungsabbruch

  T12               R14               Akkustand und Sensorfehler                         Alle Geräte angezeigt; ungültige Werte als unbekannt

  T13               R15               Mindestens zwei Kameras verbinden                  Unabhängige Zustände und Alarme, Ereignispriorisierung

  T14               R16               App Vorder-/Hintergrund                            Alarmierung und Einschränkungen dokumentiert

  T15               R17               Stückliste prüfen                                  Ist-Kosten dokumentiert; keine Sicherheitsabstriche

  T16               R19               Elektrische, thermische und IR-Prüfung             Fachgerechte Bewertung und dokumentierte Freigabe

  T17               R08/R09           Kamera/Mikrofon/Prozess gezielt ausfallen lassen   Fehler ≤3 s Ziel; Wiederanlauf, kein falscher READY-Status

  T18               —                 Entfallen (Nutzerentscheidung 08.12.2026)        Keine feste 72-h-Dauerlaufvorgabe; ID bleibt reserviert

  T19               R02               AV-Latenz messen                                   Video \<500 ms und AV-Versatz \<100 ms als Ziel
  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## T20 – Mechanische Passprobe USV-Direktmontage (D02/O15/R19)

Status: offen. Vor Inbetriebnahme ohne Akkus und Netzteil prüfen: Ausrichtung der vier Pogo-Pins, 58-mm-Lochabstand, Abstandshalterhöhe und Federweg, sichere Kontaktflächen, Bauteilfreiheit, Kurzschlussfreiheit, Stabilität und gegebenenfalls nichtleitende Abstützung. Anschließend elektrische Prüfung von Polarität, I²C-Pegeln und Versorgung unter Last; WLAN-Reichweite im montierten Zustand prüfen. Bei Fehlschlag separate Montage als Rückfalloption prüfen. Keine Herstellerfreigabe unterstellt.

Je Durchführung dokumentieren: Datum, Hardware-/Softwareversion, Aufbau, Messmittel, Soll/Ist, Ergebnis, Logs ohne sensible Inhalte, Abweichungen und Wiederholung. Keine Freigabe allein aufgrund dieser Planung.

## T21 – Reproduzierbare Grundinstallation (D11/D12/O13)

Offen auf Zielhardware: leere SD-Karte mit Imager vorbereiten; arm64/Trixie prüfen; Bash-Skript zweimal ausführen; Paketinstallation, venv-Importe, CLI-Versionen, SSH nach Neustart und unveränderte WLAN-Konfiguration prüfen. Fehler müssen einen Nichtnull-Exitcode liefern. Keine aktiven Babyfon-Dienste und keine simulierte Bereitschaft.

## T22 – Ressourcenreserve arm64 (D11/O03)

Offen: MemAvailable, PSS, CPU, Temperatur, Swap und Energie im Leerlauf, bei lokaler Erkennung, WebRTC im gewählten Kameramodus und TURN sowie im repräsentativen Betriebsprofil messen. Vorläufiges Ziel: mindestens 80 MiB MemAvailable unter regulärer Maximallast; kein OOM oder latenzerhöhendes Swapping. 32 Bit nur bei Bedarf unter identischen Bedingungen vergleichen.
## Android-Erweiterung T23–T38

Siehe [Android-Testplan](ANDROID_TESTPLAN.md). Vollständige Abnahmetests offen; konkretisiert T14 sowie Netzwerk-, Sicherheits-, Medien- und Dauertests. Erster manueller Laborlauf auf Pixel 9a: siehe [Android-Testresultate](ANDROID_TESTRESULTS.md). T37/T38 ersetzen ausschließlich die früher kollidierenden Android-IDs T21/T22.

T36 (D16): GitHub-Prerelease und Installation teilweise nachgewiesen; unabhängige Prüfsummen- und Updateprüfung offen.

## Alpha-2-Netzwerk-Labor T39–T44

Siehe [Android-Testplan](ANDROID_TESTPLAN.md) und [Netzwerkspezifikation](NETWORK_SECURITY_ALPHA2.md). Alle offen; mTLS/Discovery, echte HB-/ACK-Verbindungen, Replay-/Schema-/Limit-Prüfungen, reale Hintergrundtests und Schlüsselablage. Keine Produktabnahme.

## Externer Relay – Teiltests zu T03/T05/T06

Relay CI: Konfiguration, Authentifizierung, Routing, Spoofing, Credential-Ausgabe, Docker-Start, STUN-Binding, WSS/TLS und coturn-Prozessausfall. Ergebnisse im Aufgabenbranch; echte TURN-Allokation/Medienweiterleitung, ACL/Firewall-Negativtests, WLAN-Isolation, Peer-E2E, Dauerlauf bleiben offen. Keine Abnahme.

TURN-Protokollintegration (T03/T05/T06): [Testmatrix und Ausführung](../server/tests/README.md). Echte UDP-Allocations über UDP/TCP/TLS, Permission/ChannelBind, bidirektionale Daten, Refresh/Release, falsche/abgelaufene Credentials, IP-Sperren, Benutzerquote und Relay-zu-Relay im isolierten Docker-Netz. CI-Ergebnis separat; reale WLAN-Isolation, NAT/Firewall und WebRTC-E2E bleiben offen.

Coturn-Versionswechsel: sämtliche TURN-Integrationstests als Regression, tatsächliche Binary-Version und geschlossene administrative Ports zusätzlich prüfen. [Testmatrix](../server/tests/README.md). AMD64-CI; keine Abnahme.

Ressourcenbenchmark des externen Relays (Teilnachweis T03/T19, R17): [Benchmark-Suite](../server/benchmarks/README.md), CPU/RAM/Durchsatz/RTT/Verlust über synthetische Nutzdaten, Leerlauf und 1/2/4/8 Streams, UDP/TCP/TLS und einfache/doppelte Relay-Pfade. CI-Ergebnisse getrennt von Zielhardwaremessung; keine Abnahme.

Erste CI-Messreferenz: [RELAY_BENCHMARK.md](RELAY_BENCHMARK.md). 27 messbare Profile erfolgreich, drei 8-Dual-Profile durch Allocation-Quote abgewiesen. Keine Abnahme; Zielhardware und Langzeittest offen.

## Kamera-Module – zusätzliche Teilprüfungen zu T01/T07/T17/T22

Kamera-/Encoder- und Motion-Kurztests einschließlich Detach-Integration auf Zielhardware durchgeführt; vollständige Abnahme offen. Alte Unit-Tests nicht als ausgeführt bestätigt. Siehe [Kamera-Module](CHILD_CAMERA_MODULES.md). Keine neue Test-ID wegen bestehender ID-Kollisionen. T21 Kinderclient teilweise bestanden (Konfigurationsvergleich und Negativtest offen); T22 teilweise bestanden (Kamera-Kurztest, vollständige Pipeline offen).

## Medienprozess – Teilprüfungen zu T07/T17/T22

22 gezielte Softwaretests für YAML, MediaHealth, AnalysisWorker und CLI bestanden (lokal, Git-Blob-SHA-Abgleich, kein vollständiger CI-Lauf). Labormonitor auf Zielhardware am 03.12.2026 bestanden: einmalige Initialisierung, ca. 10 Hz, max. Analyseabschlussabstand 170,3 ms, zwei Motion-Phasen, geordnete Kamerafreigabe, Exit 0. Encoderwechsel im neuen Worker, gezielte Fehlerpfade, Audio, Ressourcen und vollständige Abnahme weiterhin offen. Keine Freigabe und keine neue Test-ID. Details: [Medienprozess](CHILD_MEDIA_RUNTIME.md).

## Ereignisgesteuertes Encoding – Teilprüfungen T07/T08/T17/T22

27 gezielte Softwaretests für EventManager, StreamController, MediaHealth und CLI bestanden (lokal, Blob-SHA-Abgleich, kein vollständiger CI-Lauf). Zielhardware-Kurztests des expliziten --lab-events-Modus am 03.12.2026 bestanden: Ruhe 0 Zyklen, Bewegung 3 Phasen und 2 Zyklen, Nachlaufverlängerung und regulärer Stopp, max. Analyseabschlussabstand 213,0/174,5 ms, 2118 Encoderframes, beide Exit 0. Vollständige Abnahme einschließlich Audio, Netzbetrieb, Fehler-Injektion und Ressourcenmessung offen. GitHub CI nach Formatierungs- und CLI-Testkorrektur erfolgreich: Lauf 47033027527, Python 3.11/3.13, jeweils 63/63 Tests; keine Änderung der Programmlogik. Keine Netzwerkübertragung oder Aufnahme. Exit 0 allein ist kein positiver Ereignisnachweis. Details: [Ereignissteuerung](CHILD_EVENT_ENCODING.md). Keine neue Test-ID oder Freigabe.

## IPC-Integration – Teilprüfungen T07/T08/T17/T22

Software-CI 47034231942 bestanden: Python 3.11/3.13, 40 korrekt formatierte Dateien und jeweils 81 Tests. 18 neue Tests für IPC/CLI, echte lokale Unix-Sockets mit simuliertem Medienstatus, Schema, Timeout, Freigabe und Reconnect. Zwei-Prozess-Hardware-Kurztest 03.12.2026 in beobachteten Funktionen bestanden: Bewegung/Nachlauf, zweimal IPC-Verlust mit OFF nach 500/483 ms, Reconnect mit Restnachlauf, kontinuierliche Analyse (229,3 ms maximal). Signalzeitpunkte/Exitcodes nicht protokolliert. Medienausfall bei laufendem Core, Bewegung ohne Core, neuer Core nach endgültigem Ende und erneute Bewegung innerhalb HOLD im IPC-Modus nicht separat belegt. Keine vollständige Abnahme, keine neue Test-ID. Siehe [CHILD_IPC.md](CHILD_IPC.md).

## Audio-Labor – Teilprüfungen T07/T17/T22

Zehn neue synthetische Tests für PCM-Kanalwahl, VOX, Hysterese, Timeout, konstanten Kanal und Prozessbereinigung; CI 47046083093 je 91/91 unter Python 3.11/3.13, Ruff erfolgreich; ALSA-Format-Teilprüfung am 04.12.2026 bestanden (S32_LE Stereo, 48 kHz, 2 s, Exit 0); kleine Perioden/Puffer (960/3840 Frames) und 60-s-Audioaufnahme am 04.12.2026 bestanden (3000 Blöcke, 2900 gültig, max. Abstand 20,2 ms, kein Clipping laut Diagnose, Exit 0). VOX bei -35 dBFS ohne Auslösung, bei -60 dBFS 19 Aktivierungsphasen/352 Blöcke und Hintergrunddrift bis -48,35 dBFS Auslöseschwelle; V2 mit fünf weiteren Regressionstests implementiert, CI 47317031633 je 96/96 unter Python 3.11/3.13 und Ruff erfolgreich; V2-Hardware-Kurztest 04.12.2026 bestanden (2998 Blöcke, 2898 gültig, 982 aktiv, 5 Aktivierungen, stabile protokollierte Schwelle -60 dBFS nach Einschwingen, max. Blockabstand 66,7 ms in Startphase, Exit 0). Längerer Geräusch-/Ruhetest, eindeutige Fehlalarm-/Empfindlichkeitsmessung, Mikrofon-Ausfall, kombinierte Last und vollständige Abnahme offen. Keine vollständige Abnahme. Siehe CHILD_AUDIO.md.

## Gemeinsame AV-Laborintegration – Teilprüfungen T07/T08/T17/T22

CI 47320049694 erfolgreich: 114/114 Tests je Python 3.11/3.13, Ruff-Lint und 47 Dateien korrekt formatiert; 18 zusätzliche Tests. Neue Softwaretests: beide Initialisierungen, Audio-Stale/Gap/Reset, kurze Geräuschereignisse, gemeinsamer Nachlauf, v2-Schema, stale Status, echte lokale Socket-Verbindung ohne Downgrade, Geräusch-only-Core, Worker-Cleanup/Fehler und YAML/CLI. Hardwaretest offen: beide Quellen separat und gemeinsam, längere Geräuschphase, Nachlaufverlängerung, Audio-Worker-Ausfall und Core-Ausfall, Ressourcenmessung. Siehe CHILD_AV.md. Keine vollständige Abnahme.

AV-Hardware-Kurztest 04.12.2026: 300 s, 15020 Audioblöcke, ca. 10/50 Hz, 2 Encoderzyklen (6991 Frames), max. Kameraabstand 136,3 ms, Audio 71,5 ms, protokollierte Video-PTS-Lücke 40,029 ms, Clipping 0. Audio-only-Start, gemeinsame Ereignisse, Motion-only-Nachlaufverlängerung und Nachlaufende beobachtet; reguläres Ende Media Exit 0, Core UNKNOWN/Exit 1 nach Trennung erwartungsgemäß. Vier geplante Zyklen nicht erreicht wegen erneuter Ereignisse. Motion-only-Start aus OFF im AV-Modus, kontrollierte Fehlalarmprüfung, Audio-Ausfalltest (Shell-Syntaxfehler, kein Signal gesendet), Ressourcen und weitere Abnahme offen. Details CHILD_AV.md. T07/T08/T17/T22 bleiben teilweise offen.

Gezielter Audio-Ausfalltest 04.12.2026 (T17-Teilprüfung) bestanden: SIGTERM an arecord, Kill Exit 0; EOF nach ca. 25 ms, FAILED nach 46 ms, Core UNKNOWN nach 100 ms, Encoder OFF nach 487 ms, Kamera geschlossen nach 940 ms relativ zu date unmittelbar vor kill. Media Exit 1, Core manuell Ctrl+C/Exit 130. Keine vollständige T17-Abnahme: physische Mikrofonfehler, blockierte Quelle, weitere Fehlerfälle und Elternclientalarm nicht geprüft. Doppelter Cleanup-Traceback als Diagnoseverbesserung vorgemerkt. Siehe CHILD_AV.md.

## R20 – Fehlertoleranter Medienbetrieb (neue Teilprüfungen, offen)

T07/T08/T17/T19/T22 ergänzen: Audio-/Videoausfall jeweils im aktiven Betrieb, Standby und Startup; gesunden Encoder ohne Neustart fortführen bzw. im Rückfall starten; getrennte Analyse-/Encoderfehler, Totalausfall, Recovery und Reconnect mit Teilausfall; fehlende Berechtigung und Lease-Ablauf stoppen beide; Alarm/Status am Elternclient, kein eingefrorenes Livebild, keine Aufzeichnung. Ressourcen/Akkulast bei dauerhaftem Rückfallstream und gemeinsame Fehlerdomänen testen. Der vorherige ALSA-SIGTERM-Test bestätigt nur das alte Gesamtabschaltverhalten und ist kein R20-Nachweis. Konkrete Testmatrix CHILD_MEDIA_RESILIENCE.md. Keine neuen Test-IDs.

R20 Stufe 1: lokaler --lab-resilience implementiert, Softwaretests für Entscheidung, Audio-Stale/Reset, simulierten Audioausfall bei aktivem/abgeschaltetem H.264, Kamera-Startfehler, Video-Fehlerinjektion im Betrieb und Totalausfall. CI 47326439216 bestanden: je 130/130 Tests unter Python 3.11/3.13, 16 neue Tests, Ruff und 52 formatierte Dateien. Hardwaretest offen. Hardwaretest A/B: arecord bei aktivem/ausgeschaltetem Encoder beenden, gleiche Videocycle bzw. automatischer Start und >30 s Weiterbetrieb; C: explizite Video-Fehlerinjektion (kein physischer Ausfall) und fortgesetzte Audioanalyse; D: Normalbetrieb. Kein Audioencoding oder Netzbetrieb. Testablauf CHILD_MEDIA_RESILIENCE.md.

R20 Stufe 1, 04.12.2026: A bestanden (DEGRADED 13 ms nach EOF-Log, 1279 weitere Frames im selben Zyklus, >50 s aktiver Videobetrieb nach Fehler, Exit 1); C bestanden (injizierter Videoausfall, OFF nach 456 ms, 1999 weitere Audioblöcke, Exit 1); D teilweise (4501 Audioblöcke, 2013 Videoframes, Exit 0, aber kein IDLE nach Erstereignis, 15 beobachtete Audioaktivierungen). B nicht durchführbar laut Nutzer wegen Geräuschauslösung schon bei ruhigem Atmen. Kalibrierung -55, ggf. -50 dBFS; B/D wiederholen, Pegel/Empfindlichkeit dokumentieren. Keine vollständige R20/T17-Abnahme. Details CHILD_MEDIA_RESILIENCE.md.

R09/R10-Kalibrierteilprüfung -55 dBFS (04.12.2026): 150 s isolierter Audio-Labortest, keine Aktivierung bei Sitzen/Atmen und simuliertem Bettdeckenrascheln 10–60 s. 12 Aktivierungen/142 Blöcke in vorgesehener normaler Sprachphase 80–100 s, keine in leiser Sprachphase 60–80 s. 7500 Blöcke, max. Abstand 36,1 ms, Exit 0. Keine vollständige Abnahme. B/D mit -55 dBFS im lokalen YAML wiederholen; spätere Vergleichskalibrierung -57 vorgeschlagen. Bewegungsereignisse und Fehleralarme separat behandeln.

R20 Stufe 1 Wiederholung B/D (04.12.2026) bestanden: B Audio-EOF aus IDLE/OFF, DEGRADED nach 21 ms, ACTIVE/erstes protokolliertes Frame nach 225 ms ab Fehlerlog, 2093 Frames in einem Zyklus, >80 s protokollierter aktiver Rückfall, Exit 1. D HOLD bis IDLE 29,906 s (Rest zu Beginn 29,88 s), Encoder OFF 507 ms später, >50 s Standby, 795 Frames, 4500 Audioblöcke, Exit 0. -55 dBFS vom Nutzer für B und D bestätigt, nicht im Log enthalten. A–D der lokalen Stufe 1 bestanden, C simuliert, keine vollständige R20/T17-Abnahme. Weitere Kalibrierung, IPC v3, Recovery, Opus, reale Fehlerarten, Ressourcen und Empfängeralarm offen. Details CHILD_MEDIA_RESILIENCE.md.

## IPC v3 – R20-Stufe 2 (T07/T08/T17/T19/T22)

Software-CI 47337072221 bestanden: je 165/165 Tests Python 3.11/3.13, 35 zusätzliche Tests, 56 formatierte Dateien, Lint bestanden. Striktes Schema, unabhängige Freigaben, Stale/Gesamtstatus, Progressionsprüfung, Lease-Ablauf trotz frischem Status, Epoch/OFF-Abgleich, Versionskonflikt, Core-Rückfall, echte Unix-Sockets und simulierte Worker/Encoder. Hardwaretests offen: beide Prozesse, Audioausfall aktiv/Standby, Video-Fehlerinjektion, IPC-Verlust trotz DEGRADED (SIGSTOP/CONT), Reconnect/OFF-Abgleich, Totalausfall, Normalbetrieb, Ressourcen. Siehe CHILD_IPC_V3.md. Keine vollständige Abnahme.

IPC-v3-Hardwareteilprüfung 04.12.2026: Test 1 in beobachteten Funktionen bestanden (Motion-/Sound-Start, normaler Nachlauf, Audio-EOF, DEGRADED 36/78 ms Media/Core ab Fehlerlog, 1906 weitere Frames im selben Zyklus, Disconnect bis OFF 461 ms, Reconnect bis ACTIVE 207 ms). Signalzeiten fehlen. Test 2 wegen ALSA-Overrun beim Start (mind. 192,931 ms, 9 Blöcke) nicht als isolierter Videoausfall auswertbar; zusätzliche Fälle Audio-Startfehler und Totalausfall korrekt behandelt (Video startet, bei Injektion beide Freigaben false, OFF nach 461 ms, IPC bleibt bis Testende). Wiederholung Test 2 erforderlich, Ursachenanalyse Xrun bei Wiederauftreten. Keine vollständige R20/T17-Abnahme. Details CHILD_IPC_V3.md.

IPC-v3-Wiederholung Test 2: beide MONITORING, Video-Fehlerinjektion aus OFF/cycle 0, Media/Core DEGRADED nach 2/103 ms, logische Audiofreigabe nach 206 ms, Kamera geschlossen nach 280 ms. 3000 weitere Audioblöcke in ca. 60 s, 4500 insgesamt, IPC verbunden, Exit 1 beider Prozesse. Kein erneuter Xrun; Clipping-Zähler 1 aus Startup konstant. Teilprüfung bestanden; aktiver Videoencoder vor Fehler und neues Sound-Ereignis nach Fehler in IPC v3 nicht nachgewiesen. Gezielter Ergänzungstest, weitere Test-3-Fälle und vollständige Abnahme offen. CHILD_IPC_V3.md.

IPC-v3-Ergänzungstest 04.12.2026 bestanden: Video-Fehlerinjektion aus ACTIVE, DEGRADED Media/Core +1/+23 ms, OFF +459 ms, Kamera geschlossen +747 ms. Audiofreigabe ohne beobachtete Unterbrechung, +3000 Audioblöcke, drei neue Sound-Aktivierungen auch im Core, Clipping 0, kein erneuter Xrun. Beide Exit 1. Kernprüfungen der lokalen Stufe 2 bestanden; zusätzliche Test-3-Fälle, Signalzeiten Test 1, Langzeit/Ressourcen, physische Fehler, Recovery und Netz-/Audioencoding-Abnahme offen. Details CHILD_IPC_V3.md.

## R20-Stufe 3 – unabhängige Recovery (T07/T08/T17/T19/T22)

Software-CI 47345077195 bestanden: je 191/191 Tests Python 3.11/3.13, 26 zusätzliche Tests, 63 formatierte Dateien, Lint bestanden. Backoff, Budget, Cleanup-Barriere, Generationsschema, alte Freigaben, Core-Hold, Lease-Verlust sowie beide Wiederanlaufrichtungen mit echten Unix-Sockets/Worker-Threads und simulierten Quellen. Hardware offen: A realer ALSA-EOF bei ACTIVE, Videozyklus gleich, Audio gen 2; B Video-Fehlerinjektion bei ACTIVE, Audio gen 1, Video gen 2, neue Keyframe-Prüfung. Weitere Fehlerarten, IPC-Verlust in Recovery, Wiederholungen und Ressourcen offen. [CHILD_RECOVERY.md](CHILD_RECOVERY.md). Keine vollständige Abnahme.

R20-Stufe 3 Hardwareteilprüfung 04.12.2026: A bestanden (realer Startup-Xrun, danach gezielter SIGTERM bei ACTIVE, Backoff 1/2 s, Audio gen 1→2→3, 4,185 s ab SIGTERM bis HEALTHY, 106 weitere Frames bis erneuter Audiofreigabe, Video gen/cycle 1, IPC epoch 1, neue VOX und IDLE). B aus OFF bestanden (Kamera geschlossen +446 ms, gen 2, HEALTHY +3,604 s, ACTIVE +3,912 s, Audio gen 1 und 6000 Blöcke final, Recovery-Hold/IDLE/erneuter VOX-Start). B aus ACTIVE, Geräuschereignis während Recovery, weitere Randfälle und Langzeit/Ressourcen offen. Keine vollständige Abnahme. Details CHILD_RECOVERY.md.

GHCR: native Build-/Unit-/Smoke-/TURN-Regression auf AMD64; Image-ID, Prüfsummen, Architektur und Revision beim Transfer auch ohne Veröffentlichung im Verify-Job prüfen. Registry-Manifest und Digest-Gleichheit von edge/SHA erst im autorisierten Veröffentlichungslauf prüfbar. Keine Produktabnahme.

R20-Stufe 3 Ergänzung B am 05.12.2026 bestanden: 150 s, Fehlerinjektion bei ACTIVE nach 60 s, Core DEGRADED +94 ms, OFF +462 ms, neue Video-Generation HEALTHY +3,518 s, ACTIVE +3,882 s, Audio gen 1/7499 Blöcke, vier Sound-Aktivierungen während Ausfall/Recovery auch im Core, IPC epoch 1, normaler Nachlauf und OFF. Keine protokollierten Xruns, keine PTS-/Max-Gap-/Clipping-Messung im Log. Lokale Kernprüfungen abgeschlossen, weitere Randfälle und vollständige Abnahme offen. CHILD_RECOVERY.md.

## Lokale Medienpfade – Diagnose und Abschluss (05.12.2026)

D0–D8 als lokale Teilprüfungsbezeichnungen, keine neuen globalen T-IDs: Vorbereitung/ALSA-Aushandlung, isolierte Audio-Referenz, wiederholbare Start-/Puffervergleiche, Bestätigung, Ereignis-/Ressourcentest, Recovery-/IPC-Randfälle, Dauerlauf und weitere Medienbausteine. [Detaillierter Testplan](CHILD_MEDIA_DIAGNOSTICS.md). Implementierte Diagnose, neue Hardwaremessungen offen; bestehende Health-Grenzen und Standardwerte unverändert.

Diagnose-CI 47513105873: 209/209 Softwaretests je Python-Version 3.11/3.13, Ruff und 66 formatierte Dateien bestanden. Neue Runner-Syntax-/CSV-Tests und simulierte Recovery-Integration bei aktiver Diagnose bestanden. D0–D8 Hardwarevalidierung offen.

D0-Hardwareparameter 05.12.2026 bestätigt (ALSA 80/160/240 ms exakt, alle Exit 0). D2a: 1/5 Starts mit Xrun, Audio gen 2, 4 ohne Fehler, alle Cleanup bestätigt, keine Clipping-Ereignisse laut Zusammenfassung; Startstabilität nicht bestanden. Rohlogs/Exit-Codes/Throttling nach Lauf fehlen. D1, D2b/c, D3a/b folgen. Details CHILD_MEDIA_DIAGNOSTICS.md.

D1/D2b/c/D3a/b: fünf isolierte Audioläufe und 20 weitere AV-Starts ohne Xrun/Recovery; D2a 1/5 Xrun während libcamera-Initialisierung vor Kamera-/Encoderstart, Audio-Recovery +3,133 s ab Fehlerlog. Alle 25 AV-Cleanup bestätigt. D2c video-first 80 ms bester Kandidat (Audio max. 23,61 ms, Analyse max. 213,01 ms). D4 je 20 weitere Starts parallel/video-first 80 ms, abwechselnde Gruppen. Exit-Codes/Throttling-Dateien und übrige AV-Rohlogs noch offen. CHILD_MEDIA_DIAGNOSTICS.md.

D4 am 05.12.2026 bestanden: je 20 parallel/video-first 80 ms, 40/40 Media Exit 0, Core Exit 1 am regulären Media-Ende, 40/40 Cleanup, 80/80 Throttling 0x0, kein Xrun/Recovery/Clipping, IPC epoch 1. Audio max. 145,21 vs. 25,54 ms, Analyse max. 162,92 vs. 211,87 ms, beide MONITORING Median 3,334 vs. 6,065 s. Nur ein paralleler Lauf mit Encoderaktivität; D5–D8 offen. Dynamische Startkoordination separat prüfen. CHILD_MEDIA_DIAGNOSTICS.md.

D4a/D4c/D4b.2: je 20/5/5 erfolgreiche dynamische Starts im definierten Umfang, D4b mit 1 s 5/5 korrekte Startfreigaben, 4/5 ohne unerwarteten Fehler (ein Xrun, Recovery erfolgreich). D4.3 Standardwechsel im IPC-v4-Recovery-Modus implementiert: Software-Regression mit/ohne Diagnose, beide Recovery-Richtungen und einmalige Koordination; Hardware-Sollprüfung fünf reguläre Starts ohne Diagnose/Startreihenfolge-Override. Status für D4.3 offen. Keine vollständige R20/T17-Abnahme. Details CHILD_MEDIA_DIAGNOSTICS.md.

D4.3 Software-CI 47560755541 für Commit 9eac47d bestanden: je 229/229 Tests unter Python 3.11 (18,97 s) und 3.13 (18,62 s), Ruff-Lint und Formatprüfung erfolgreich (67 Dateien). Vier zusätzliche Testfälle gegenüber 225, einschließlich Default-Timeout-Validierung und Recovery-Integration ohne Diagnose. Zielhardware-Regression des neuen Defaults bleibt offen. Kein Merge/Release/Deployment oder Produktfreigabe.

D4.3 Hardware-Regression am 05.12.2026 bestanden: fünf reguläre Recovery-Starts mit implizitem dynamischem Standard ohne Diagnose, 5/5 motion_healthy, Media MONITORING Median 5,188 s, Core 5,272 s, beide Generationen 1, kein Xrun/Recovery, IPC epoch 1 bis regulärem Testende, Cleanup laut Skript bestätigt, 10/10 Throttling 0x0. Keine periodischen Metriken; Encoder durchgehend OFF. D4b-Stressbefund bleibt offen; Startdiagnose im vorgesehenen Umfang abgeschlossen, D5 folgt. Keine Produktfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D5 (06.12.2026): 6 Teiltests bei -55 dBFS/50 cm, alle Media Exit 0, kein Xrun/Recovery, vollständiges Cleanup, 10556 H.264-Frames; D5a bestanden, D5g technische Dauerlast bestanden (24,998 fps), Ereignistrennung D5b/c/d/e teilweise bzw. nicht eindeutig (vorzeitiger HOLD und zusätzliche Motion). Gezielte Wiederholung nach IDLE/OFF und kontrollierter Umgebung empfohlen. Nutzerentscheidung: -55 dBFS beibehalten, keine -57-Vergleichskalibrierung; D5f nicht ausgeführt, Empfindlichkeits-/Fehlalarmnachweis offen und spätere Anpassung bei Bedarf. Keine Code-/Konfigurationsänderung, keine Betriebsfreigabe. CHILD_MEDIA_DIAGNOSTICS.md.


Nutzerentscheidung 06.12.2026 – D5 vorläufig beendet: Die beobachtete technische Encoderstabilität genügt für die Fortsetzung der Entwicklung. Keine Wiederholung D5b/c/d/e (D5.2) oder D5f in dieser Phase. Bestehende Motion-Parameter und lokal konfigurierte VOX-Schwelle -55 dBFS unverändert; Anpassung der Auslöseempfindlichkeit bei Bedarf anhand späterer praktischer Erfahrungen nach sicherer Produktvalidierung. D5a und technische D5g-Lastprüfung bestanden; übrige Ereignisprüfungen behalten ihren tatsächlich erreichten Teilstatus, Empfindlichkeits-/Fehlalarmnachweis zurückgestellt, nicht bestanden erklärt. R09/R10/R20 unverändert, keine vollständige Abnahme oder Einsatzfreigabe. Nächster Entwicklungsschritt D6 (IPC-/Recovery-Randfälle), danach D7/D8. Nur Dokumentation; keine Code-/Konfigurationsänderung, kein Merge/Deployment.

D6-Erstversuch 06.12.2026: D6a vor Fehlerinjektion wegen arecord-Identitätsprüfung im externen Testskript abgebrochen, kein Xrun/Recovery, beide Worker sauber beendet, Konfiguration unverändert. Runner r2 mit Dateiidentitätsvergleich und detaillierten Identitätsmarkern statt starrem exe-Zielnamen, lokale Selbsttests bestanden; Zielhardware-Wiederholung D6a offen, D6b–f nicht begonnen. Keine Änderung der Medienimplementierung. CHILD_MEDIA_DIAGNOSTICS.md.

D6a Wiederholung mit Runner r2 am 06.12.2026 bestanden (12/12 Prüfungen): tatsächliches ALSA-Binary aplay, acht Identitätschecks erfolgreich, SIGTERM an eigenen arecord-Prozess aus bestätigtem IDLE/OFF. Video-Rückfall ACTIVE +413 ms, Audio gen 2 HEALTHY +3,130 s ab Signal, Backoff 1,027 s, Video gen 1/IPC epoch 1 erhalten. Regulärer 30-s-Recovery-Hold, Encoder OFF 496 ms nach Core IDLE, 822 Frames in einem Zyklus, keine weiteren Fehler/Xruns, vollständiges Cleanup. Media/Core Exit 1 erwartet; Skript Exit 0, Throttling 0x0, Konfiguration unverändert. D6b–f und weitere D6g-Prüfung offen. Keine vollständige R20-Abnahme, keine Codeänderung oder Betriebsfreigabe. CHILD_MEDIA_DIAGNOSTICS.md.

D6b–f Hardwareprüfung 06.12.2026 bestanden: 7/7 Teiltests, 99/99 Prüfungen, mit D6a 111/111. Totalausfall mit IPC epoch 1 erhalten; Budgetreset nach 60,012 s, Backoffs 1,040/2,013/4,042/8,011/16,039 s, EXHAUSTED gen 6 mit weiterlaufendem Video. Core-Pause 8 s, beide Freigaben widerrufen, gesunde Kamera bleibt OFF bis Reconnect epoch 2. Verspäteter Core, Media-Neustart am selben Socket bei laufendem Core und IPC-v3-Ablehnung erfolgreich. Kein unerwarteter Xrun/Fehler, 28/28 finale/Restart-Cleanup-Nachweise, 14/14 Throttling 0x0. D6a–f im definierten Umfang abgeschlossen, D6g gezielte Softwareprüfung noch offen, danach D7. Keine vollständige Produktabnahme; nur Dokumentation. Details CHILD_MEDIA_DIAGNOSTICS.md.

D6g 06.12.2026 bestanden: zehn zusätzliche Softwarefälle für permanente Initialisierungsfehler, EXHAUSTED/BLOCKED, Cleanup-Barriere, alte IPC-Epoch und veraltete Einzel-/Gesamtstatus. CI 47663706659 (eb647e0) je 239/239 Python 3.11/3.13, Ruff und 67 Dateien bestanden. Vorherigen Testaufbaufehler durch zu große Fake-Clock-Zeitverschiebung korrigiert; keine Laufzeitcode-/Konfigurationsänderung. D6 im definierten lokalen Laborumfang abgeschlossen, D7 (30 min/2 h) folgt. Keine vollständige Produktfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D7b 06.12.2026: 2-h-Medienlauf unter natürlicher Haushaltslast vollständig durch Rohlogs belegt, 40 Encoderzyklen/159748 Frames, ca. 88 % Encoderlast im nominalen Messfenster, 25,000 fps, Analyse 10/50 Hz, keine ungeplante Recovery/Xruns, gen 1/epoch 1, finales Worker-Cleanup bestätigt. Media-RSS +272 KiB (5-min-Mediane), Swap 0, Tmax 54,23 °C. Ein Clipping-Sample; Runner-Abschluss fehlt, nur initiales Throttling 0x0, keine weiteren Marker/Exitcodes/End-Konfigurationsprüfung. Ursache des Runner-Abbruchs offen; formaler D7-Abschluss nicht bestätigt, D7a nicht separat ausgeführt. Nachträgliche Rohlog-Auswertung, Systemlogs/Throttling prüfen, keine 2-h-Wiederholung allein wegen unregelmäßiger Reize empfohlen. Keine Laufzeitcodeänderung oder Betriebsfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D7-Nachtrag 06.12.2026: Nutzer schloss SSH kurz nach Start; Runner-Verlust plausibel, kein OOM-Kill laut Nutzer. Boot 16:08:22 vor Test, nachgereicht get_throttled=0x0 im selben Boot. Technische Dauerlaufprüfung abgeschlossen, formaler Runner-Nachweis weiterhin unvollständig (Exitcodes/Endhash/Marker fehlen; Clipping 1, D7a nicht separat). D8 folgt separat; keine Betriebsfreigabe. Details CHILD_MEDIA_DIAGNOSTICS.md.

D8a (06.12.2026): separater Branch feature/child-media-components auf PR-33-Basis 2c9dd88. Entwurf für getrennte Quellen-/Analyse-/Encoderzustände, selektive Recovery und explizit versionierte Freigaben; IPC v4 bleibt unverändert. CHILD_MEDIA_D8.md enthält Arbeitspakete D8a–e. scripts/check_d8.sh prüft GStreamer-/PyGObject-Verfügbarkeit und synthetischen Opus-Rundlauf ausschließlich lokal; Zielhardwaretest offen. Kein Runtime-Umbau, keine neue verbindliche Entscheidung, keine Betriebsfreigabe.

D8a Zielhardware 06.12.2026 bestanden: GStreamer 1.26.2, sieben Plugins vorhanden, synthetischer 2-s-Opus-Rundlauf mit EOS/NULL in 0,22749 s gst-launch-Ausführungszeit (nicht Codec-Latenz). PR #33 gemergt, D8-Branch mit main abgeglichen, PR #34 Entwurf. D8b.1 isolierte Komponentenmonitore/PCM-Queues implementiert, 18 neue Tests; CI 47691912893 je 257/257 Python 3.11/3.13, Ruff/70 Dateien bestanden. Noch keine Laufzeitintegration oder selektive Recovery, keine IPC-/Konfigurationsänderung, kein Deployment. D8b.2 folgt, siehe CHILD_MEDIA_D8.md.

D8b.2 (06.12.2026): eigenständiger AudioSourceWorker/VoxWorker mit begrenzter PCM-Übergabe, unabhängigen RecoveryPath-Budgets und Quell-/VOX-Generationsabgleich. 11 zusätzliche Tests mit simulierten Quellen und echten Threads. Bestehende IPC-v4-Laufzeit und Konfiguration unverändert; noch keine CLI-/Hardwareintegration oder Opus-Ausgabe. CI-Nachweis im PR #34, Details CHILD_MEDIA_D8.md. Keine Betriebsfreigabe.

D8b.3 (06.12.2026): eigenständiger VideoComponents-Laborbaustein, dauerhafter Kamera-Callback, separater Motion-Worker mit 2-Frame-Queue, selektive Motion-/Encoder-Recovery, explizites Encoder-OFF, Quellgeneration und kurze lokale Laborfreigabe. Gemeinsame native Hardwaredomäne bei unbestätigtem Cleanup gesperrt. Neun neue Softwaretests; CI-Nachweis im PR #34. Noch keine CLI-/IPC-/Hardwareintegration, keine Netzfreigabe. Details CHILD_MEDIA_D8.md; D8c folgt.

D8c.1 (06.12.2026): IPC-v5-Schema mit sechs Komponenten, Statushistorie, epoch-/quell-/encodergebundener einmaliger Freigabe und expliziter OFF-Quittierung; Core-Entscheidung mit Analyse-/Encoder-/Quell-Fallback und Nachlauf. Vorhandener Unix-Socket-Server um expliziten v5-Dispatch erweitert, v1–v4 unverändert. CHILD_IPC_V5.md beschreibt Vertrag und notwendige D8c.2-Laufzeitadapter. Simulierte Status-/Socket-Tests; CI-Nachweis im PR #34. Keine CLI-/Hardwareintegration, Opus oder Netzfreigabe. D8c.2 offen.

D8c.2 (06.12.2026): gemeinsame v5-Laborlaufzeit mit dynamischem Start, echten Fortschrittszeitpunkten, reservierten H.264-Token, expliziter Core-/Media-CLI --lab-ipc-v5, Reconnect/Lease und Cleanup. Zehn Integrationstests; CI-Nachweis im PR #34. Opus UNAVAILABLE, DEGRADED/FALLBACK und Core Exit 1 erwartet; H.264 nur lokal verworfen. Zielhardwareprüfung offen; D8d folgt nach Smoke-Test. Keine Änderung von IPC-v4-Modus, Konfiguration oder Produktfreigabe. Details CHILD_IPC_V5.md.

## R21 – Zwei Elternclients je Kinderclient (offene Teilprüfungen zu T01/T02/T03/T04/T05/T06/T07/T08/T10/T12/T13/T17/T19/T22)

- Einen, danach zwei Elternclients separat koppeln; beide gleichzeitig überwachen denselben Kinderclient. Ereignisse, Bild/Ton (gewähltes Kamerabildfeld), Akku- und Gesundheitszustand an beiden prüfen.
- WLAN eines Elternclients trennen, Anwendung beenden, wiederverbinden und Peer widerrufen: anderer autorisierter Peer bleibt ohne Überwachungsunterbrechung aktiv; betroffener Elternclient meldet Verbindungsverlust gemäß R08, widerrufener Peer erhält keine Medien mehr.
- Paralleler manueller Abruf, Stop/Lease-Ablauf eines Peers, langsamer Empfänger und gleichzeitige Ereignisse: kein unbeabsichtigtes Stoppen des anderen Peers, kein eingefrorenes Livebild. R20-Medienfehler an beiden Empfängern anzeigen; intakter Pfad bleibt verfügbar.
- LAN ohne Internet, DIRECT mit beiden Elternclients, Relay bei Client Isolation und gemischte lokale/Relay-Routen prüfen; gemeinsame AP-/Serverausfälle gesondert bewerten und alarmieren.
- R15 weiterhin prüfen: mehrere Kinderclients je Elternclient, darunter ein Kinderclient mit zwei Empfängern.
- Auf Zielhardware CPU/RAM, Encoderanzahl, WLAN-Uplink, Paketverluste, Startlatenz, A/V-Versatz, Temperatur und Akkulaufzeit im Ein- und Zwei-Empfänger-Betrieb messen; repräsentatives Nutzungsprofil prüfen. Keine Verschlechterung der Sicherheits- und Alarmanforderungen akzeptieren.

Status: geplant, nicht ausgeführt. Bestehende Zielwerte und verbindliche Anforderungen gelten weiter; keine Freigabe aus Ein-Empfänger-Tests ableiten.

## R22/R23 – geplante Teilprüfungen (07.12.2026)

- R22: berechtigte Änderung und persistenter Neustart, ungültige Werte, unberechtigte/alte Anfragen, zwei Elternclients mit gleicher Revision, Media-Übernahmefehler und Rollback, geheime Felder nicht auslesbar; Ausfall-/Sicherheitsalarme bleiben wirksam.
- R23: Setup ohne WLAN über Linux-Elternclient und Android-App, bereits gekoppelt und Erstkopplung, falsche Identität/Replay/MITM, Tastergrenzen/Reset-Konflikt, Timeout/Widerruf, beschädigte/zu große Nachrichten, Verbindungsabbruch und falsches WLAN-Passwort, Rückkehr zum alten Profil; WLAN/BLE-Koexistenz und Energie messen.
Status R22/R23: offen. Lokalen Betrieb ohne Internet, Rollback und Alarm bei tatsächlichem Verbindungsverlust prüfen; keine Portal-Anmeldung als Voraussetzung.

### R24 – zurückgestellte Teilprüfungen (nicht im aktuellen Abnahmeumfang)

- R24: Laborportal mit HTTP-Redirect, HTTPS-Login, Nutzungsbedingungen/Voucher, getrennte Freigabe je Gerät, abgelaufene Sitzung, Client Isolation, kein Internet ohne Portal, CAPPORT soweit vorhanden, ungültiges Zertifikat, JavaScript/Cookies, Anmeldefehler, Reconnect/Rollback, kein offener Proxy/Geheimnisleck. Lokale Überwachung ohne Internet und Alarm bei tatsächlichem Verbindungsverlust prüfen; erlaubter Reiserouter/DIRECT als Alternativen. Ressourcen des Browserpfads messen. Keine universelle Portal-Kompatibilität unterstellen.

Status R24: zurückgestellt, nicht ausgeführt; erst nach erneuter Freigabe einplanen. Bestehende Test-IDs bleiben unverändert.

D8c.2 Zielhardware-Smoke-Test 07.12.2026 bestanden: Runner D8c2-r1, 90 s, zwei IPC-Epochen mit zwei H.264-Zyklen (~25 fps in Stichproben), reservierte Token [1,1]→[1,2]→[1,3], keine Quellen-/Analyse-Recovery, Timeout-Start 4065,651 ms, alle vier Aufnahme-/Analysekomponenten gesund nach 6,244 s, Opus erwartungsgemäß UNAVAILABLE. Media/Runner Exit 0, Core zweimal Exit 1 erwartungsgemäß, Cleanup bestätigt, Throttling vor/nach 0x0, Konfiguration unverändert. Keine vollständigen Last-/Latenzstatistiken, gezielte Fehler-/Lease-Prüfung und Gesamtabnahme offen. D8d folgt; Details CHILD_IPC_V5.md. Keine Codeänderung oder Betriebsfreigabe.

D8d (07.12.2026): lokale GStreamer-Opus-Kodierung im IPC-v5-Labor, eigene PCM-Queue und Encoder-/Recovery-Token, separate Codec-Worker, keine Medienaufzeichnung/Netzausgabe. Initialer Warmup ohne künstlichen Recovery-Hold. Softwaretests mit Codec-Double; CI-Nachweis im PR #34. Native Python-GStreamer-/Zielhardwareprüfung und D8e offen. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d Hardwareversuch 07.12.2026: synthetischer Python-GStreamer-Test mit 1.26.2 an StructureWrapper.get_name() abgebrochen, D8d.2 nicht gestartet; Runner Exit 1, Konfiguration unverändert, Throttling 0x0 vor/nach. Korrektur mittels fester Gst.Caps und is_subset(Mono-Opus), sieben direkte pull()-Regressionstests. Nativer Wiederholungstest erforderlich, CI-Nachweis im PR #34. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d-Wiederholung 07.12.2026: D8d.1 bestanden (100/100 echte Opus-Pakete, 7914 Byte, Cleanup bestätigt, GStreamer 1.26.2). D8d.2 teilweise bestanden: beide Encoder auf Zielhardware aktiv, selektive H.264-Recovery nach encoder_pts_gap bei Erststart, Opus bleibt aktiv. Regulärer HOLD-Ablauf erzeugt kurz DEGRADED und unbeabsichtigten RECOVERY_HOLD/Neustart ohne protokolliertes neues Ereignis. Beide Core Exit 0, Media/Runner Exit 1; Cleanup/Throttling 0x0/Konfigurationshash bestätigt. Nacharbeit Startkoordination, Stopp-/Frischeauswertung und Diagnose vorgeschlagen; keine Grenzwertlockerung. D8d.2/D8e offen. Details CHILD_IPC_V5.md. Keine Codeänderung oder Produktfreigabe.

D8d.2-Nacharbeit (07.12.2026): Opus-vor-H.264-Core-Freigabestaffelung, expliziter STOPPING-Status, begrenzte IDLE-Stopptransaktion ohne künstlichen Recovery-Hold, echte Fortschrittszeitpunkte nach nativen Operationen, PTS-/Start-/Stoppdiagnosen. Sechs neue Regressionstests; CI-Nachweis im PR #34. Frische-/PTS-/Lease-Grenzen unverändert; echte Fehler weiterhin sichtbar, keine neue Freigabe ohne sichere OFF-Quittierung. Zielhardwarewiederholung offen; v5 Media/Core gemeinsam aktualisieren. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d-r2 (07.12.2026): nativer Opus-Test erneut bestanden; drei gestaffelte Starts ohne H.264-PTS-Fehler; zwei vollständige Nachläufe STOPPING→IDLE ohne unbeabsichtigten Neustart. Ein Opus-Pipelinefehler (RuntimeError) während erstem nativem H.264-Start (298,517 ms), selektive Recovery erfolgreich, Media/Runner Exit 1, Core zweimal Exit 0. Alle neun Modulhashes stimmen mit 96f3497 überein; Cleanup/Throttling/Konfiguration bestätigt. Stoppkoordination im Testumfang bestanden, D8d.2 wegen Opus-Fehler offen; spezifische Codecdiagnosen und wiederholte Erststarts vorgeschlagen, keine Grenzwertänderung. Details CHILD_IPC_V5.md. Keine Codeänderung/Produktfreigabe.

D8d.2 erweiterte Opus-Diagnostik (07.12.2026): spezifische Pipeline-/Bus-/Flow-Fehlercodes, PCM-/appsrc-Spitzenbelegung, optionaler appsink-Zähler, kompakte Zyklusmetadaten und Push/Pull-/Paket-Timing; keine Rohdaten. Appsink-Füllstand auf GStreamer 1.26.2 nicht verfügbar. Acht neue Softwaretestfälle; CI-Nachweis im PR #34. Parameter unverändert; gezielte frische Erststarttests offen. Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d-diag-r1 (07.12.2026): fünf frische Media-Prozesse, vier fehlerfrei, alle fünf gemeinsame AV-Kodierung und Cleanup bestätigt. Lauf 1 component_startup_timeout vor erstem PCM (Opus-Nativstart 1598,256 ms), selektive Recovery 16,599 ms, Opus ACTIVE 2,620 s nach erstem Core-ACTIVE. Weitere Erststarts 509–595 ms, keine Queuefehler, PCM-Peak 1/4, appsrc 0–1/2, 3639 akzeptierte Opus-Pakete, mindestens 1815 H.264-Frames. Zehn Modulhashes stimmen mit 27b1ae8 überein; Runner Exit 1, Konfiguration/Throttling sauber. Ursprünglicher D8d-r2-Pipelinefehler nicht reproduziert. Vorinitialisierung ohne reale PCM und getrennte Startzeitmessung vorgeschlagen, keine Grenzwert-/Codeänderung. D8d.2/D8e offen. Details CHILD_IPC_V5.md.

D8d.2 (07.12.2026, Nutzerentscheidung): H.264 vor Opus bei gemeinsamem Start, danach einmalige GStreamer-Vorinitialisierung (GI/init_check/Plugin-Laden, keine Pipeline oder PCM). Video bei Vorbereitung/Fehler weiterhin verfügbar, keine neue Freigabe bei unbestätigter Vorbereitung. Separates Vorbereitungsbudget 5 s, alle bisherigen Encoder-/Frische-/Lease-/Puffergrenzen unverändert. Softwaretests und Hardwarevergleich, Details CHILD_IPC_V5.md. Keine Produktfreigabe.

D8d-diag zweite Messreihe (07.12.2026): fünf frische Media-Prozesse 5/5 fehlerfrei, H.264 fünfmal vor Opus, Vorinitialisierung Mittel 491,835 ms, Opus-Nativstart Mittel 25,129 ms (−95,4 % gegenüber bisherigen erfolgreichen Erststarts). Core-Ereignis bis Media-ACTIVE Video/Audio im Mittel 345/637,2 ms; 3760 Opus-Pakete, mindestens 1917 H.264-Frames, keine Recovery/PTS-/Queuefehler. Alle Exits 0, Cleanup, Modulhashes 10/10 zu 9f1bb63, Konfig/Throttling sauber. H.264-Stopp 415,444 ms nach IPC-Trennung in Lauf 4 erneut beobachtet. D8d im bisherigen Testumfang abgeschlossen, D8e folgt (u. a. Kaltboot, vollständige Nachläufe, Fehler/Lease/Last). Ursprünglicher RuntimeError nicht reproduziert; keine vollständige Produktfreigabe. Details CHILD_IPC_V5.md. Nur Dokumentation.

D8e gestartet (07.12.2026): D8e.1 Kalt-/Neustart und früher Core mit natürlichem Vorbereitungsfenster, D8e.2 sechs vollständige Nachläufe in einer IPC-Epoch, neue Token und stabiles IDLE. Separater Runner test_D8e_1_2.sh r1, Syntax und Logparser lokal geprüft, Hardwarelauf offen. D8e.3 selektive Komponentenfehler, D8e.4 Lease/Reconnect, D8e.5 Ressourcen/Timing, D8e.6 Dauerlauf geplant. Referenz 9f1bb63 mit 361/361 Tests; keine Laufzeitcodeänderung. Details CHILD_MEDIA_D8.md. Keine Produktfreigabe.

D8e12-r1 Hardwareauswertung (07.12.2026): D8e.1 teilweise bestanden (Frühereignis und H.264 ACTIVE während Vorbereitung nachgewiesen, PTS-Lücke 240,033 ms bei Grenze 120 ms, selektive Recovery, Video-Fortschrittsunterbrechung 1,829 s; Media Exit 1). D8e.2 6/6 reguläre 30-s-Nachläufe und stabiles IDLE in gleicher Epoch, Motion/VOX abwechselnd nachgewiesen, keine Fehler, Media/Core Exit 0. Langer H.264-Stopp early 425/412 ms, reguläre Stopps cycles 27–38 ms. Beide Cleanup bestätigt, Hash/Throttling sauber, Runner Exit 1. Vorschlag Vorinitialisierung vor Aufnahme-Anlauf zur Vermeidung der Überlappung, keine Grenzwertlockerung; noch nicht umgesetzt. D8e.1 Nacharbeit, D8e.3–6 offen. Details CHILD_MEDIA_D8.md. Nur Dokumentation, keine Produktfreigabe.

D8e.3 (07.12.2026): Nutzer stellt Erststartoptimierung zurück; D8e.1 bleibt teilweise bestanden. Einmalige gezielte Health-Fehler für sechs Komponenten und Vorbereitungs-Exception im expliziten zeitbegrenzten v5-Labor implementiert. Zehn neue Softwaretestfälle, CI noch zu bestätigen. Separater Runner test_D8e_3.sh r1, Bash/Python-Syntax geprüft, Hardware offen. PTS-/Frische-/Lease-/Recovery- und Startparameter unverändert; Details CHILD_MEDIA_D8.md. Keine Produktfreigabe.

D8e.6 (08.12.2026): zweistündiger lokaler Haushaltsdauerlauf mit natürlicher unregelmäßiger Auslösung, keine feste Zykluszahl oder künstliche Reize. Runner separat, Details CHILD_MEDIA_D8.md; Hardwareprüfung offen. T18 entfällt; Sicherheits- und Funktionsanforderungen bleiben bestehen.

D9a (08.12.2026): isolierter Sensormodusvergleich 1920×1080/1640×1232/1440×1080 bei 25 fps, ScalerCrop/SPS/PTS/Lores und Hardwareencoding. R01 priorisiert Bildfeld, D9b entfällt. Hardwareprüfung offen; T01 insgesamt weiterhin offen. Details CHILD_CAMERA_D9.md.

## Ergänzung 09.12.2026 – DEGRADED-Alarm und D9e

R08/R20, T08/T17 und entsprechende App-Prüfungen: mit monotone FakeClock und später realer Statusübertragung prüfen: 0,999 s DEGRADED ohne Alarm; anhaltend ab 1,000 s Alarm fällig (reale Ausgabeverzögerung separat messen); mehrere getrennte kurze Phasen ohne kumulierten Alarm; Wiederholungsstatus ohne Timer-Neustart; Statusanzeige sofort; Erholung, Sitzung/boot_id-Wechsel, alte/fehlende Statusmeldungen, unabhängige Kinderclients und gleichzeitiger Link-/Totalausfall/sonstiger Alarm. Zustandswechsel zeitnah, aktuelle gültige Statusgrundlage an der Alarmgrenze; keine zusätzliche Verzögerung anderer Alarme. Umsetzung und Hardware offen, keine neue Test-ID.

D9e: gezielte 30-min-Regression mit vorhandenem D9c-Runner und manueller Ereigniszeit-/Positionsnotiz; Details CHILD_CAMERA_D9.md. Bekannte Stoppabweichung separat dokumentieren, keine Lockerung von Test-/Laufzeitgrenzen. D9d zurückgestellt, T18 entfällt.

09.12.2026: D9e 30-min-Regression vollständig gelaufen, 16 vollständige AV-Zyklen plus Abschlusszyklus, keine Prozess-/Komponenten-Recovery oder Pufferfehler, fünf bekannte kurze DEGRADED/STOPPING-Abweichungen (Runner Exit 1). Strikt teilweise bestanden, gemäß D9d-Rückstellung ausreichend zur Prototypfortsetzung; lokale Entwicklung vorläufig abgeschlossen, WebRTC-Laboranbindung als nächster Schritt. Bildqualität/Empfindlichkeit, isolierte VOX-Regressionsabdeckung, Stopp-Ereignisrandfall, Alarmregel, Netz-/Sicherheits-/Langzeitabnahme offen. Siehe CHILD_CAMERA_D9.md. Keine Produktfreigabe.


## Ergänzung 15.12.2026 – D10c Encoder-Runtime (Teilprüfungen T07/T08/T17/T19)

Neue Unit-/Worker-Integrationstests für D10b-Zeitintervall, PCM-Zeitmetadaten, D10c-Opus-Anker, fehlende Zeitstempel, Session-/IPC-/Generationswiderruf, Ablauf der Lease, unabhängigen Queueüberlauf und lokale Erkennung bei Medienwiderruf. Keine neuen Abnahme-IDs. Pi: begrenzter lokaler IPC-v5-Opt-in-Test, Bewegung/Geräusch, Ruhe/Nachlauf, erneuter Zyklus und Cleanup; beide kodierten Pfade müssen tatsächlich Daten geliefert haben, keine Ausgabefehler. Siehe CHILD_WEBRTC_D10.md. Netzwerk, physische AV-Synchronität und produktive R20/R21-Abnahme bleiben offen. Keine Hardwareprüfung ausgeführt.


### Ergänzung 15.12.2026 – D10c Runtime-WebRTC

Vorheriger lokaler Encoder-Hardwarelauf: Encoderübergabe bestanden, Gesamttest teilweise bestanden (selektive Motion-Recovery während Vorbereitung, Ursache offen). Neue Softwaretests: PTS-Ledger, gemischte RTP-Listen, selektiver Widerruf nach appsrc, alte Sitzungen, abgelaufene Aufnahmezeit, kontinuierliche PTS bei neuem Encoderzyklus, Loopback-SDP-Negativtest. Neuer Pi-Test mit lokalem Peer/RTP-only-Empfänger, Vorlauf gesperrt, beide Medien nach CONNECTED, Medienpause und erneute Generation, Cleanup. Details CHILD_WEBRTC_D10.md; keine neue Test-ID, keine Produkt-/Android-/AV-Sync-Abnahme. Native Prüfung offen.


### Ergänzung 15.12.2026 – D10c Android-Runtime-Vergleich

Neue Softwaretests: begrenzte kontinuierliche Core-Freigabe mit OFF-Ack/Permission/Frische, READY vor Live, Alive-Lease, falsches READY, EOF, Epoch/Generationswechsel, DONE ausschließlich nach bestätigtem Cleanup, TLS-Pollframing und Bash-Syntax. Native 15-/60-s-Vergleiche mit vorhandener Alpha-28-App (P01/P02-Teilprüfung) statt weiterer Loopback-Hardwaretests; Pi-/Android-Logs, kontinuierliche Medienraten, Ressourcen, kein Vorlaufversand, Output-/PTS-/Gate-Fehler null, core_exit=0, done=true, Runner Exit 0. Dann P05/P06/P08 und negative Autorisierungstests. Keine neue Abnahme-ID; R08/R10/R20/R21, physische AV-Sync und Produktfreigabe offen.

### Ergänzung 15.12.2026 – D10c getrennte Transportworker

Neue Regressionen mit echten Workerthreads und GStreamer-Doubles: blockierter Video-push-buffer bei weiterhin möglicher Audioübergabe und separater Owner-Prüfung; erneuter Start/Mischbetrieb abgelehnt; Worker-Ausnahme widerruft Gate; Join-Timeout verweigert RTP und verhindert paralleles Pipeline-NULL. Wiederholung des 15-s-Android-Vergleichs nach CI, gleicher Runner/Alpha 28, zusätzliche Abnahmefelder transport_mode=workers, worker_errors null/null, workers_joined=true, keine Video-/Audio-Faults, kontinuierliche Wiedergabe und regulärer STOP/DONE. Keine weiteren Loopback-Hardwaretests. Native Prüfung offen.

### Ergänzung 15.12.2026 – D10c Producer-Weckung

Regressionen: Angebot vor und während Wait, nur betroffenen Track beim Übergang leer->nicht leer benachrichtigen, Sessionende/Close/Stop/Leaseablauf wecken, alte Sitzung nicht mit neuer Queue verwechseln, IPC-Widerruf trotz Weckung, echte getrennte Worker mit Doubles ohne Fallback-Timeout, Kapazitätsretry ohne neues Angebot. Nach CI Android-15-s-Vergleich wie bisher, worker_wait_mode=event, idle_data_ready bei Leerlauf, keine Output-Faults/Workerfehler, Join/Cleanup und DONE, Pi-/Android-Logs. Keine neue Loopback-Hardwareprüfung. Native Durchsatzwirkung offen.

### Ergänzung 15.12.2026 – D10c Schritt 5a Profilierung

Tests der PTS-Korrelation, Historienbegrenzung, Reset, Lock-Warte-/Haltedauer inklusive Exception, profilierten tatsächlichen IPC-Widerrufsprüfung und Pad-Doubles, optionaler Aktivierung sowie kurzer Live-Ressourcenmessung. Nativer 15-s-Android-Vergleich mit --profile-transport, bei Bedarf Kontrolllauf ohne Schalter. Stufenmatched/unmatched, count/total_ns/max_ns, Callback-Wand-/Thread-CPU-Zeit und Lock-Warte-/Haltedauer, live_resources, bisherige Output-/RTP-/Cleanup-Kriterien und Android-Export auswerten. Kein Beweis der exakten nativen downstream-Push-Dauer durch Pad-Probes. Zielhardware offen.

### Ergänzung 16.12.2026 – D10c Motion-Isolation

Referenzserie 3x15 s/1x60 s erfolgreich, ein erholter Freeze. Runtime --lab-no-motion --profile-transport, 15 s, gleiche Aufnahmebedingungen, Standard-Audiostart-Timeout als Störfaktor beachten. Softwaretests: beide Medienpfade und Widerruf ohne MotionWorker/Luma-Kopie, korrekte UNAVAILABLE-Metadaten, Core-Sonderabschluss nur bei erwarteter Abschaltung und frischen aktiven übrigen Pfaden, DONE/Fehler und Flag-Weitergabe. Hardware: 3x15 s, bei Erfolg 60 s; Marker, CPU/Stufen/Locks, Output-Faults, Bild-/Tonfortschritt und Cleanup. Keine Produktabnahme.

### Ergänzung 16.12.2026 – D10c RTP-Fragmentvergleich

Softwaretests für begrenzte AU-Historie, Marker/Sequenz-Umlauf/Buffer-List-Zählung, relative Zeiten und Reduktion der Rohmetadaten, Gate-Vertrag mit und ohne Diagnose, Vorregistrierung/Push-Bestätigung beider Sender, Runtime-Option. Hardwarevergleich: aus aktuellem Aufgabenbranch test_android_real.sh --trace-fragments (15 s, ALSA 160 ms) und test_android_runtime.sh --lab-no-motion --trace-fragments (15 s), ohne --profile-transport; gleiche Szene/WLAN/App, vollständige Pi-/Android-Logs. AU-Größe/NAL-Struktur, relative PTS, Marker und Fragmentfortschritt entry/admit/drop/sink sowie Fehlerzeitpunkt auswerten. Native Push-Rückkehr nicht durch Sink-Probe nachgewiesen. Native Prüfung offen.

### Ergänzung 16.12.2026 – VOX-Isolation

Vier Analysemodi mit Worker-Doubles, keine VOX-Instanz/PCM-Verbraucher, beide Medienpfade und selektiver Widerruf, exakte Core-Laborabschlussprüfung einschließlich falscher Flags/Fehler/Stale, zeitliche Begrenzung sowie Host-Flag-Weitergabe und DONE/Cleanup. Nativer 15-s-Vergleich --lab-no-motion --lab-no-vox --trace-fragments ohne --profile-transport. Prime- und Live-IDR-Fragmentzeiten, Marker, CPU, Medienfortschritt und Cleanup vergleichen. Früherer Opus-Vorbereitungsstart als Störfaktor. Hardwareprüfung offen.

### Ergänzung 16.12.2026 – Referenzstart im Runtime-Labor

Softwaretests für READY-Barriere, kein Capture vor bestätigtem Video-Push, vier Analysemodi, korrekte Video-/Audio-Grants, Generation/Lease/Frische, Fehler bei frühem STOP und Cleanup. Native 15 s mit --lab-reference-start --lab-no-motion --lab-no-vox --trace-fragments, keine große Profilierung. Prime-Fragmentzeiten, erste Live-IDR, Startup-Reihenfolge und Zeitpunkt erster Pushes/Marker prüfen. Unveränderte Lease/Heartbeat/Android-Startfristen können bei verzögertem Start früher greifen als 7 s. Keine Produktabnahme.

### Ergänzung 16.12.2026 – erweiterte RTP-Startup-Diagnose

32 Live-AUs plus Prime, relative Zeit-/CPU-Marken, erste Aufnahmeöffnung und Opus-Start, echte IPC-Grant-Markierung, erste Push-/RTP-Freigabe, Rückstau vor nicht übergebener AU. Regressionstests: Limit/Marker, monotone relative Zeitmarken und CPU-Fenster mit Testuhr, erster Kapazitätsfehler samt AU-Ordinal, Audio-/Grant-/Opus-Reihenfolge in allen Analyse-/Startup-Modi, unveränderte Freigabe und unabhängiger Audiopfad. Hardware: 15 s --lab-reference-start --lab-no-motion --lab-no-vox --trace-fragments ohne umfangreiche Profilierung; spätere IDR und Audio-Startup mit Rückstau korrelieren. Native Prüfung offen.
## 15.12.2026 – Alpha 28 Referenzstand und P09

[Alpha-28-Gerätebefunde](CHILD_WEBRTC_ALPHA28_RESULTS.md): PR #84 / Merge 8c03d860, CI bestanden; P01, P04 (3600 s ohne vollständigen Sitzungsneuaufbau, Exit 0, 23/23 ICE-Nachprüfungen, vier kurze Video-Frühwarnungen, kein Quellen-/Cleanup-Fehler), P07a–d (P07d gezielt falscher Client-Pin) und P01-Kontrolltest bestanden. Keine Produktfreigabe; P02/P03 frühere Revisionen. [P09/T19 Messaufbau und Auswertung](CHILD_WEBRTC_P09.md) vorbereitet: unabhängige externe Kamera/Ton, mindestens zehn Klackereignisse Anfang/Ende eines 600-s-Laufs, physische Video-/Audio-Latenz und AV-Versatz mit Unsicherheitsintervallen. Messung offen, P08/P10 offen. Keine Änderung an Medienlaufzeit, Android-APK, PKI oder Sicherheitsfristen; IPC-v5-Produktintegration und D10d/e offen.

### I4.6.12 – Prüfstand 27.12.2026

Ausgangspunkt ist die Häufung von Überläufen bei laufender Fünf-Sekunden-Messung mit I4.6.11. Bei 54 von 55 Überläufen lag eine Medienmessung höchstens 500 ms entfernt. Die Einzelfunktion als Ursache ist ungeklärt. Der [Messvergleich M0 bis M3](I46_TESTPLAN.md#i46129--messvergleich-m0-bis-m3) prüft den Einfluss bei gleicher Bitrate und unverändertem WLAN.

- I4.6.12.1 bis .3 prüfen Messaufwand, getrennte native Worker und Warteschlangengrenzen.
- I4.6.12.4 und .5 prüfen Start, IDR und zeitliche Zuordnung von Kamera- und ALSA-Ausfällen.
- I4.6.12.6 und .7 prüfen ICE-Abdeckung, Statusmeldungen, Verarbeitungsverzögerung und Verbindungsende.
- I4.6.12.8 und .9 umfassen die synthetische Lastmatrix und den integrierten Gerätevergleich.

Softwarezwischenstand 24444de4 mit bestandener Python- und WebRTC-CI. Die Ergebnisse pro Revision stehen im Pull Request. Die Geräteabnahme bleibt offen.
