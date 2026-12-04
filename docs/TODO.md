# Offene Aufgaben

  -----------------------------------------------------------------------------------------------------------------------------------
  ID                Priorität         Aufgabe                                                                       Status
  ----------------- ----------------- ----------------------------------------------------------------------------- -----------------
  O01               Hoch              UPS-Revision, Zelltopologie, zulässige Zellen, Schutz und Power-Path prüfen   Offen

  O02               Hoch              IR-Bestrahlung und Thermik fachgerecht bewerten                               Offen

  O03               Hoch              arm64/Trixie, H264Encoder und I²S-Overlay testen                             Offen

  O04               Hoch              Stromverbrauch Tag/Nacht und Ladebetrieb messen                               Offen

  O05               Hoch              Pairing, TLS-Bindung, signiertes SDP und Replay-Schutz spezifizieren          Offen

  O06               Hoch              Relay-Rendezvous bei blockiertem mDNS und beidseitiger Isolation definieren   Offen

  O07               Hoch              Kamera-/Audiofehler, Heartbeat und Alarmierung implementieren                 Offen

  O08               Mittel            Akku-Fuel-Gauge, Messrichtung, Kalibrierung und Abschaltung prüfen            Offen

  O09               Mittel            Gehäuse, Antennenfreiraum und Zugentlastung entwerfen                         Offen

  O10               Mittel            Elternclient-Hardware und Mehrstream-Kapazität bestimmen                      Offen

  O11               Mittel            IPC- und Wire-Schemas, Rollen, Konfigurationsvalidierung festlegen            Offen

  O12               Mittel            Serverbetrieb, Kosten, Zugangsdaten und App-Hintergrundbetrieb klären         Offen

  O13               Mittel            Repository, Installationsskript, systemd-Units und CI anlegen                 Teilweise

  O15               Hoch              USV-Direktmontage mechanisch prüfen (T20), vor Inbetriebnahme                 Offen

  O14               Mittel            Wiederanlauf nach Shutdown, Tasterkonflikte und Werksreset testen             Offen
  -----------------------------------------------------------------------------------------------------------------------------------

Nächster Schritt: O15, O01 und O03; keine endgültige Beschaffung der Akku-/IR-Komponenten vor Kompatibilitätsprüfung.

## Android-Aufgaben (O21 teilweise umgesetzt, übrige offen)
O13: Grundinstallationsskript vorhanden; Zielhardwaretest, Dienstimplementierung und systemd-Units offen.

| ID | Priorität | Aufgabe |
|---|---|---|
| O16 | Hoch | SDK/AAR/ABI/Lizenz und H.264/Opus-Interop-Spike (T27/T35) |
| O17 | Hoch | FGS, Doze, OEM, Alarmkanäle und Gerätematrix validieren (T37/T38/T23/T30) |
| O18 | Hoch | DIRECT-AP-Rolle, Provisionierung, WLAN/ICE-Routing und Rechte prüfen (T24/T25/T35) |
| O19 | Hoch | Android-Identität, TLS, Backup/Widerruf mit O05 spezifizieren (T26/T31) |
| O20 | Hoch | Mehrkamera-Zustände, Audioauswahl, Sensorfehler und ACK/Lease mit O07/O11 spezifizieren (T28/T34) |
| O21 | Mittel | Android-Grundgerüst, lokale Simulation, CI und Messprofil teilweise umgesetzt; CI und erster manueller Laborlauf erfolgreich; externer Simulator und vollständige Geräteprüfung offen (T29/T32/T33) |
| O22 | Hoch | Teilweise erledigt: Schlüssel/Secrets laut Nutzer eingerichtet; erster GitHub-Prerelease veröffentlicht und installiert; unabhängige Prüfsummen-/Updateprüfung offen (D16/T36) |

## Alpha-2-Netzwerk (D19, vorgeschlagen)

O05/O11/O19/O20: gemeinsamer Labor-Wire- und TLS-Entwurf dokumentiert; Review, Zertifikatsprovisionierung und Implementierung offen. Produkt-Pairing/Signaling bleiben offen. O18: WLAN-Routing/Discovery und Berechtigungen im Labor prüfen. O21: externer Python-Simulator im separaten Entwicklungschat, Android-Transport danach/parallel; T39–T44 offen. Keine neuen Aufgaben-IDs erforderlich.

Simulator Alpha 2: erster Implementierungsentwurf auf Aufgabenbranch; O21 teilweise umgesetzt. T39–T44, Empfängerprüfung von request_id-Eindeutigkeit und Ressourcenmessung offen. Produktaufgaben unverändert.

Android Alpha 2 Abschnitt 1: O20/O21 teilweise umgesetzt (Codec, Transportabstraktion, Sitzungsüberwachung und lokale Simulation). O19 (Zertifikatsimport/TLS), O18 (WLAN/mDNS), realer WSS-Adapter, Export/konfigurierbare UI-Verzögerung und Interop offen; keine Abnahme.

Alpha 2 Abschnitt 2: O19 teilweise implementiert (Labor-PKI-Import, AndroidKeyStore-Container, TLS-Kontext und Verwaltungsoberfläche). T39/T44 Geräte-/Interop-Teilnachweise offen; produktive Identität/QR-Pairing O05 weiterhin offen. Nächster Schritt WSS/WLAN-Adapter (O18/O20/O21) mit verpflichtender Prüfung vor Upgrade.

Alpha 2 Abschnitt 3: O18/O20/O21 teilweise implementiert (WSS, lokale manuelle IPv4, WLAN-Bindung, Status und FGS). Discovery/IPv6/Netzauswahl/Diagnoseexport in Abschnitt 4, Gerätetest/Paketmitschnitt/Interop-Nachweis T39–T44 offen. Keine Servercode- oder Wire-Änderung.

Externer Relay: O06/O12 teilweise implementiert (WSS-Rendezvous, coturn, Docker/GHCR-Workflow). Produkt-Wire und Clientadapter O05/O11, TURN-Integration, Härtung, Lastmessung und Veröffentlichung offen; siehe [Relay](../server/README.md).

Externer Relay: automatisierte TURN-Protokollintegration als Teilnachweis zu O06/O12 ergänzt. Reale Netz- und WebRTC-Integration, Host-Härtung, Ressourcenmessung, ARM64 und Veröffentlichung weiterhin offen. [Testmatrix](../server/tests/README.md).

O12 (hoch vor Internetfreigabe): coturn-Paketversion auf Sicherheitsupdates prüfen/wechseln (Debian Security Tracker, siehe SECURITY.md), Regressionstests einschließlich IPv4-/IPv6-ACL und Wiederverbindung wiederholen. Aufräumfristen fehlgeschlagener Allokationen und Wiederverwendung von 5-Tupeln separat messen.

O12: Aktualisierung auf coturn 4.19.2 aus festem Upstream-Commit implementiert. Regression in Relay CI, ARM64-Runtime, SBOM/CVE-Prüfung und Ressourcenmessung offen. Der alte Paketversionsblocker ist adressiert, keine Produktfreigabe. [Builddetails](../server/turn/README.md).

O12: automatisierte Relay-Ressourcenmessung implementiert (GitHub Actions und Linux-Docker-Host). CI-Ergebnisse und Zielserver-Wiederholungen auswerten, coturn-Quoten anhand des Zielprofils bewerten, Ressourcenlimits erst nach Messung ändern. [Benchmark](../server/benchmarks/README.md).

O12: erste CI-Benchmark-Messreferenz erfolgreich ([Ergebnisse](RELAY_BENCHMARK.md)); acht Single- oder vier Dual-Streams für kurze synthetische Last nachgewiesen. Weitere Dual-Allokationen abgewiesen. Quotenentscheidung, Wiederholung auf Zielhardware, Dauerlauf und Sicherheitsprüfung offen.

Alpha 2 Abschnitt 4/5: Discovery/UI/AlarmSettings/Diagnoseexport im Aufgabenbranch, zusätzliche Mehrserver- und Routenwechsel-Interop. O17–O21 teilweise umgesetzt; 30-min-/8-h-Gerätetest, HB/ACK-Aussetzeranalyse, Paketmitschnitt und Android-Keystore/TLS-/NSD-Abnahme offen. Keine Produkt-Pairing-/Media-Freigabe. T36 Release/Update und T39–T44 offen. [Geräteablauf](ANDROID_LAB_CHECKOUT.md).
