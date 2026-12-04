# Offene Aufgaben

  -----------------------------------------------------------------------------------------------------------------------------------
  ID                Priorität         Aufgabe                                                                       Status
  ----------------- ----------------- ----------------------------------------------------------------------------- -----------------
  O01               Hoch              UPS-Revision, Zelltopologie, zulässige Zellen, Schutz und Power-Path prüfen   Offen

  O02               Hoch              IR-Bestrahlung und Thermik fachgerecht bewerten                               Offen

  O03               Hoch              arm64/Trixie, H264Encoder und I²S-Overlay testen                             Teilweise

  O04               Hoch              Stromverbrauch Tag/Nacht und Ladebetrieb messen                               Offen

  O05               Hoch              Pairing, TLS-Bindung, signiertes SDP und Replay-Schutz spezifizieren          Offen

  O06               Hoch              Relay-Rendezvous bei blockiertem mDNS und beidseitiger Isolation definieren   Offen

  O07               Hoch              Kamera-/Audiofehler, Heartbeat und Alarmierung implementieren                 Teilweise

  O08               Mittel            Akku-Fuel-Gauge, Messrichtung, Kalibrierung und Abschaltung prüfen            Offen

  O09               Mittel            Gehäuse, Antennenfreiraum und Zugentlastung entwerfen                         Offen

  O10               Mittel            Elternclient-Hardware und Mehrstream-Kapazität bestimmen                      Offen

  O11               Mittel            IPC- und Wire-Schemas, Rollen, Konfigurationsvalidierung festlegen            Teilweise

  O12               Mittel            Serverbetrieb, Kosten, Zugangsdaten und App-Hintergrundbetrieb klären         Offen

  O13               Mittel            Repository, Installationsskript, systemd-Units und CI anlegen                 Teilweise

  O15               Hoch              USV-Direktmontage mechanisch prüfen (T20), vor Inbetriebnahme                 Offen

  O14               Mittel            Wiederanlauf nach Shutdown, Tasterkonflikte und Werksreset testen             Offen
  -----------------------------------------------------------------------------------------------------------------------------------

Nächster Schritt: O15, O01 und O03; keine endgültige Beschaffung der Akku-/IR-Komponenten vor Kompatibilitätsprüfung.

O13: Grundinstallationsskript vorhanden; Zielhardware-Installation wiederholt erfolgreich (Konfigurationsvergleich/Negativtest offen); Dienstimplementierung und systemd-Units offen.

O03/O07: Kamera-/Encoder-Kurztests bestanden, adaptive Motion-Grundfunktion getestet; lokaler Monitoring-Kurztest der neuen Laufzeitmodule bestanden; bisherige Laborwerte siehe CHILD_LAB_RESULTS_2026-12-01.md, Schnittstellen siehe CHILD_CAMERA_MODULES.md.
## Android-Aufgaben (alle offen)

| ID | Priorität | Aufgabe |
|---|---|---|
| O16 | Hoch | SDK/AAR/ABI/Lizenz und H.264/Opus-Interop-Spike (T27/T35) |
| O17 | Hoch | FGS, Doze, OEM, Alarmkanäle und Gerätematrix validieren (T21–T23/T30) |
| O18 | Hoch | DIRECT-AP-Rolle, Provisionierung, WLAN/ICE-Routing und Rechte prüfen (T24/T25/T35) |
| O19 | Hoch | Android-Identität, TLS, Backup/Widerruf mit O05 spezifizieren (T26/T31) |
| O20 | Hoch | Mehrkamera-Zustände, Audioauswahl, Sensorfehler und ACK/Lease mit O07/O11 spezifizieren (T28/T34) |
| O21 | Mittel | Android-Grundgerüst, Simulator, CI und Messprofil anlegen (T29/T32/T33) |

O07/O11/O13: Lokaler Medienprozess mit YAML-Validierung, MediaHealth und Analyseworker implementiert. 22 gezielte Softwaretests laut bisherigem Testprotokoll bestanden; lokaler Monitoring-Hardware-Kurztest 03.12.2026 bestanden. Nächster Schritt: ereignisgesteuerte Encodersteuerung im expliziten lokalen Labormodus und Prüfung des neuen Workers während Encoderwechseln. Encodersteuerung, IPC, Watchdog und produktiver Dienst fehlen. Siehe CHILD_MEDIA_RUNTIME.md.

O07/O11/O13: Ereignislogik und lokaler Encodercontroller mit Fortschrittsprüfung implementiert; 27 gezielte Softwaretests bestanden. Lokale Hardwaretests --lab-events am 03.12.2026 bestanden (Ruhe, Nachlaufverlängerung, zweiter Encoderzyklus, kontinuierliche Analyse). Nächster Softwareschritt: IPC und Zustandsabgleich; CI-Formatprüfung und vollständige Testsuite in Lauf 47033027527 unter Python 3.11/3.13 bestanden; kein Merge. IPC, Audio, manuelle Lease, autorisierte Empfänger und externer Watchdog offen. Siehe CHILD_EVENT_ENCODING.md.

O07/O11/O13: IPC-Labormodi Core/Media, Socket-Server/Client, Statusabgleich, 3-s-Laborfreigabe und Core-Ereignisentscheidung implementiert. CI 81/81 je Python 3.11/3.13 erfolgreich. Zwei-Prozess-Hardware-Kurztest 03.12.2026 in beobachteten Funktionen bestanden (2 IPC-Verluste, OFF, Reconnect, Restnachlauf, Analyse). Signalzeitpunkte/Exitcodes fehlen; Medienverlust bei laufendem Core, Bewegung ohne Core, erneuter Core-Start nach Ende, HOLD-Verlängerung im IPC-Modus und Ressourcenmessung offen. Nächste Entwicklungsphase Audio/INMP441; restliche IPC-Teilprüfungen vor Freigabe. Getrennte Dienstkonten, Watchdog, Audio, Netzfreigabe und vollständige Protokollfunktionen offen. Siehe CHILD_IPC.md.

O03/O07: Audio-Laborstufe 1 implementiert. ALSA-Overlay, S32_LE-Format, kleine Puffer und 60-s-Aufnahme erfolgreich; VOX -35 dBFS ohne Aktivierung. Kalibrierlauf -60 dBFS mit 19 Aktivierungen, Hintergrunddrift beobachtet. V2-Hardware-Kurztest bestanden: 982 aktive Blöcke, stabile Schwelle -60 dBFS nach Einschwingen; längerer Sprach-/Ruhetest offen. Nächste Entwicklungsphase kombinierte Medienüberwachung, IPC-Geräuschstatus und Opus. Elektrische/PCM-Bitprüfung und Ausfalltests offen. Keine Freigabe. Siehe CHILD_AUDIO.md.

O03/O07/O11: gemeinsame AV-Labormodi mit AudioWorker, Mediengesundheit, IPC v2 und Bewegung ODER Geräusch implementiert. Zwei-Prozess-Hardware-Kurztest in beobachteten Funktionen und gezielter ALSA-Prozessausfalltest bestanden (Core UNKNOWN nach ca. 100 ms, Encoder OFF nach ca. 487 ms). Nächster Entwicklungsschritt GStreamer/Opus-Laborintegration. Motion-only-Start aus OFF im AV-Modus, weitere Audiofehlerfälle, Core-Ausfall im AV-Modus und Ressourcenmessung offen. Doppelten Cleanup-Traceback bei Medienfehler vereinfachen. Ressourcen, Audio-/Kamera-Synchronisierung und Netzbetrieb offen. Siehe CHILD_AV.md.

**Prioritätsänderung 04.12.2026 – R20/O07/O11:** Vor Opus/WebRTC zunächst getrennte Fehlerdomänen, unabhängige Medienlebenszyklen, DEGRADED, getrennte Freigaben und IPC-v3-Konzept implementieren/testen. Gesunder Medienpfad bleibt bei isoliertem Fehler erhalten; kontinuierlicher Rückfall vorgeschlagen. Audio-only-Encoding nach Opus, Alarmierung am Elternclient/App später prüfen. Vorherige AV-Tests bleiben historische Teilnachweise, neue Fehlerstrategie noch nicht getestet. Siehe CHILD_MEDIA_RESILIENCE.md.

R20/O07 Stufe 1: getrennte lokale Audio-/Video-Fehlerdomänen und DEGRADED-Labormodus implementiert. CI 47326439216 erfolgreich (130 Tests je Python 3.11/3.13). Hardwaretest A/C bestanden; B wegen VOX-Überempfindlichkeit blockiert, D ohne Fehler, aber Nachlaufende offen. Nächster Schritt VOX-Kalibrierung (-55, ggf. -50 dBFS als lokaler Testwert), B/D wiederholen, danach IPC v3, feinere Fehlerklassifikation und unabhängige Recovery; Opus anschließend. Alte v2-Freigabe unverändert. Keine Freigabe.

VOX: -55-dBFS-Kurztest unterdrückt ruhiges Atmen und simuliertes Bettdeckenrascheln, normale Sprache erkannt, leise Sprache nicht. B/D mit -55 als Laborwert wiederholen; spätere Kalibrierung -57 und ggf. zusätzliche Merkmale/Diagnostik, Einstellbarkeit am Elternclient vorsehen. Keine pauschale Anhebung auf -50 oder endgültige Schwellenentscheidung.
