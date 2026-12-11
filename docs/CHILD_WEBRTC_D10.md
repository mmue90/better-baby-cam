# D10 – WebRTC-Medienübertragung

Stand 09.12.2026. D9e teilweise bestanden, für Fortsetzung ausreichend; D9d zurückgestellt. R01, R06/R07/R08/R10/R18/R20/R21 unverändert. Kein Produktbetrieb.

## Entwicklungsstufen

| Stufe | Inhalt | Stand |
|---|---|---|
| D10a | Synthetischer H.264-/Opus-WebRTC-Transport, lokaler und direkter Zwei-Host-Labortest | Implementiert; native CI bestanden, Pi/WLAN offen |
| D10b | Begrenzte Übergabe tatsächlicher kodierter H.264-AUs und Opus-Pakete, Zeitbasis, Start/Stopp und Schlüsselbild | Offen |
| D10c | Echte Medien mit IPC-v5-Ereignissteuerung, authentifizierte Sitzungsfreigabe und unabhängige Fehlerpfade | Offen |
| D10d | Zwei autorisierte Empfänger (R21), getrennte Warteschlangen, kein zweiter Encoder, Ressourcen/Fehler | Offen |
| D10e | Empfängerinteroperabilität, Alarmregel, Latenz, AV-Sync, Netz-/Sicherheitsregression | Offen |

Stufen können nach Befund angepasst werden. Produkt-Pairing, mDNS, Direkt-AP und Relay/TURN bleiben nach bestehender Planung offen. D10a nutzt ausschließlich synthetische Quellen; keine Kamera-/Mikrofonfreigabe und kein IPC. D10b erfordert explizite Sicherheitsgrenze vor echten Daten. Das bestehende H.264-VideoEncoder-Objekt liefert EncodedFrame-Bytes mit Zeitstempel; der Opus-Pfad liefert aktuell nur PacketInfo-Metadaten (keine Nutzdaten). D10b muss Nutzdaten sicher und begrenzt übergeben, ohne die vorhandene lokale Überwachung durch Rückstau zu blockieren. Keine Rohmedien über IPC v5. Epoch-/Generation-/Lease- und Quellenfrische sowie gesonderte autorisierte Peer-Sitzung vor Ausgabe prüfen; nach Widerruf Queues verwerfen. Ein Peer darf keinen anderen blockieren. Gemeinsame monotone Zeitbasis für AV erforderlich (Opus-PTS derzeit relativ zur PCM-Ursprungszeit, H.264-Zeitstempel in µs; nicht einfach beide auf null setzen und Synchronität annehmen). Empfänger bei neuer Sitzung erst ab geeigneter SPS/PPS/IDR-Grenze; H.264 1640×1232/25 fps, Baseline Level 4.0, kein Re-Encoding als Normalpfad. Konkrete Schnittstelle und Nebenläufigkeit vor D10b festlegen.

## D10a – Transport-Spike

Modul babycam.media.webrtc_lab, explizite CLI, keine Dienstaktivierung. Sender: bewegtes 320×240-Testbild 25 fps (OpenH264 Software nur im synthetischen Test), 440-Hz-Ton 48 kHz mono, H.264/Opus → RTP → webrtcbin (ICE/DTLS-SRTP). Empfänger: webrtcbin → Depay/Decode → fakesink; Bildzahl und PCM-Samplezahl, kein Audio-/Video-Playback, keine Dateien. SDP Offer/Answer nach vollständigem ICE Gathering, zwei verschlüsselte RTP-Medien, SHA-256-Fingerprint, nur Host-Kandidaten, kein STUN/TURN-Server. Native DTLS-Prüfung durch GStreamer. Keine manuelle Zertifikatsprüfung als Ersatz für das spätere Produkt-Pairing.

--local: zwei Prozesse auf einem Host, Signaling über private Prozesspipes. --ssh USER@HOST: SSH-stdin/stdout als authentifizierter vertraulicher Signaling-Kanal, Host-Key muss vorher vertrauenswürdig bekannt sein, BatchMode und StrictHostKeyChecking, kein neuer Signaling-Server und keine Portweiterleitung. Gegenseitige Identität im Labor über vorhandenen SSH-Hostkey und SSH-Anmeldung, nicht über Babycam-Pairing. Medien laufen direkt über ICE, nicht durch SSH. Host-Kandidaten können mehrere lokale Interfaces umfassen; WLAN-Pfad und ausgewähltes Interface nicht allein durch Testresultat belegt. Nur im isolierten, vertrauenswürdigen Labor-LAN ohne weitere Netzrouten verwenden. WSL2-NAT kann direkte ICE-Erreichbarkeit verhindern; lokaler Pi-Test zuerst, für Zwei-Host-Test Linux mit direkter LAN-Erreichbarkeit (WSL ggf. mirrored networking). Keine Weiterleitung oder unsichere SSH-Ausnahme als Workaround. Kein externes Signaling.

Framing: begrenzte JSON-Zeilen (max. 64 KiB), erwartete Sequenz offer→answer→stop→done, doppelte/unbekannte Schlüssel und unzulässige SDP-Profile abweisen. SDP/ICE-Geheimnisse nicht ausgeben, keine Medien speichern. Kontrollierte Fristen und Cleanup, zusätzlich äußerer timeout (SIGKILL/Stromausfall keine garantierte Bereinigung). Passkriterien: beide CONNECTED, beide dekodierten Medien vorhanden, 20–30 Bilder/s und 40000–56000 PCM-Samples/s im 5–60-s-Fenster, bestätigtes Sender-/Empfänger-Cleanup. Keine Aussage zu echter A/V-Synchronität, lückenloser Medienübertragung, tatsächlichem WLAN-Interface, Sicherheit gegenüber einem bereits autorisierten SSH-Peer oder Produkt-Pairing. D10a nutzt weder echte Sensoren noch den Pi-Hardwareencoder; kein Nachweis der realen Ressourcenlast.

### Ausführung auf Pi

Bestehende Babycam-Prozesse beenden; beaufsichtigtes Labor. Checkout des Entwicklungsbranches aktualisieren und wie bei D9c installieren (pip --no-build-isolation --no-deps ./child-client). Vorhandene YAML bleibt unverändert. Prüfe erforderliche GStreamer-Plugins und GI-Typelibs; insbesondere openh264enc/dec aus plugins-bad. Bei fehlenden Plugins nicht auf ein ungeprüftes Paket ausweichen. Dann:

```bash
timeout --kill-after=5s 120s /opt/babycam/venv/bin/python -m babycam.media.webrtc_lab --local --seconds 15
```

Zwei Hosts: gleicher Modulstand auf Linux-Empfänger (Checkout genügt, Python3 mit GI und Plugins), etablierter SSH-Login auf Pi, echte Host-Key-Prüfung. Vom Repo-Stamm:
```bash
PYTHONPATH=child-client/src timeout --kill-after=5s 120s python3 -m babycam.media.webrtc_lab --ssh USER@PI_IP --seconds 15
```
USER@PI_IP ersetzen. Ausgabe und etwaige Fehlermeldungen für Auswertung erfassen. Keine Schlüssel/SDP in Logs. Keine weitere Konfiguration, kein Reboot nötig. Native Prüfung offen; lokale Entwicklungsumgebung ohne GI/GStreamer. Referenzen: https://gstreamer.freedesktop.org/documentation/webrtc/ und https://gstreamer.freedesktop.org/documentation/openh264/openh264enc.html .


### Softwareprüfung und Branch

D10a wurde zunächst als Commit e3b11828907bd8f6425286c423fce9c0aec633fc erstellt. Die Aktualisierung von feature/child-media-components schlug mit Connectorfehler fehl; daher separater Folgebranch feature/child-webrtc-d10a auf D9e-Stand 67d5932853e30c66a336ee5a78437dcf15b6a980. PR #34 unverändert; Anlegen eines Folge-PR gegen den bisherigen Branch wurde mit HTTP 422 (base invalid) abgelehnt. Kein Merge. Für D10a Checkout des neuen Folgebranches. Python CI 48383134791 nach Formatkorrektur: 400/400 Tests je Python 3.11/3.13, Ruff-Lint und Format bestanden. CI-Formatprüfung gibt zusätzlich Diff aus; keine Lockerung. Separater Workflow webrtc-lab-ci.yml installiert native GStreamer-Pakete in GitHub CI und prüft lokalen Zweiprozess-Rundlauf. Initiale native Tests 48383226856/48383453801 fehlgeschlagen: Sender-Segfault beim Setzen der lokalen SDP-Beschreibung (C-Stack gst_webrtc_session_description_copy/gst_sdp_message_copy). Lebensdauer des geliehenen Promise-Werts als plausible Ursache identifiziert; Fix 54338219b6c4239df6f14a1fd050f45f8203f05a kopiert die SDP-Beschreibung vor Freigabe des Promise. Native Wiederholungsprüfung und Zielhardware offen. Kontrollierte Phasendiagnose und faulthandler nur im synthetischen Test. Kein Rückgriff auf reale Medien oder Abschalten von Sicherheitsprüfungen.


### Native CI nach SDP-Lebensdauerfix

Commit 54338219b6c4239df6f14a1fd050f45f8203f05a: WebRTC lab CI 48383679557 erfolgreich (Ubuntu x86_64, GStreamer 1.28.2, System-Python 3.14). Zwei separate Prozesse, lokale private Signaling-Pipes, ICE/DTLS-SRTP-Verbindungszustand CONNECTED beider Peers, 10,009 s Messdauer, 251 dekodierte Videoframes (25,079 fps), 482880 PCM-Samples (48246,832 Samples/s), Sender Exit 0, beide NULL-Cleanup bestätigt. Python CI 48383679318 beide Versionen erfolgreich (Lint, Format, pytest); native Test behebt den beobachteten SDP-Crash in diesem Aufbau. Kein WLAN-, Pi- oder realer Kamera-/Mikrofonnachweis. D10a nächster Schritt lokal auf Ziel-Pi, danach optional zwei Hosts im isolierten LAN. Erst danach D10b echte Encoderdaten mit eigener Autorisierungs-/Zeitbasisprüfung. D9-Implementierung unverändert; keine Produktfreigabe. 

### D10a – erster Pi-Test (10.12.2026)

D10a-local.log: Sender erreicht pipeline/start/offer/answer, Empfänger bricht mit „RTP-Empfangspfad fehlgeschlagen“ ab. Der alte pad-added-Callback fasst sämtliche Exceptions unter dieser Meldung zusammen. Keine konkrete Exception, Caps, GStreamer-Version oder erfolgreiche Dekodierung nachgewiesen. Ursache offen. Plausible Hypothese: inkompatibler Gst.StructureWrapper beim Zugriff auf Caps-Felder; derselbe API-Typ wurde in gst_opus.py bereits durch direkte Caps-Vergleiche vermieden. Alternativ fehlende/nicht fixierte Caps, unerwarteter Track oder Linkfehler.

Korrektur: direkte Vergleiche fixierter application/x-rtp-Caps mit Gst.Caps.is_subset (media und encoding-name), ohne Structure-Wrapper. Expliziter Fallback auf query_caps nur bei fehlenden aktuellen Caps. Unbekannte/nicht fixierte Caps, doppelte Tracks und Linkfehler weiterhin ablehnen; erste Callback-Fehlerstufe und kontrollierte Ursache (bei fremder Exception nur deren Typ) sowie erfolgreiche RTP-Zuordnung und GStreamer-Version ausgeben. Keine SDP-/ICE-/Mediennutzdaten loggen; keine Lockerung von Sicherheitsgrenzen. Neue Mock-Tests für Klassifikation, fehlende/inkompatible Caps, beide Caps-Quellen, Diagnose, Linkfehler, Duplikat. Zusätzlich Debian-Trixie-x86_64-Native-CI für nähere GI-/GStreamer-Versionsabdeckung; nicht identisch mit Raspberry Pi OS/arm64. Native CI und Pi-Wiederholung offen. PR #39 inzwischen nach main gemergt; Korrektur im separaten Folgebranch fix/d10a-rtp-receiver-caps. D10b bleibt offen. Kein Deployment.

Nachtrag zur Prüfung (11.12.2026): Python CI 48582927781 und WebRTC lab CI 48582927788 bestanden am ursprünglichen PR-Stand ef22ef6; auch die PR-Läufe 48582974259/48582974219 sind erfolgreich. Die erneute lokale Pi-Empfängerprüfung wurde auf Nutzerwunsch eingestellt. Keine Bestätigung der Fehlerursache auf Pi/arm64; keine Produktfreigabe. Beim Konfliktabgleich mit main bleiben die Korrektur und Tests unverändert.

A3b Android-Anschluss (10.12.2026): separates einmaliges Labor-Signaling über TLS 1.3/ALPN im Simulator-Modul, unveränderte synthetische D10a-Pipeline, lokale ICE-Adressbindung. Native mTLS-Interop erfolgreich; Pi/Android-WLAN offen. Keine D10b-/IPC- oder Encoderänderung. [A3b-Aufbau](ANDROID_A3B_MEDIA_LAB.md).

10.12.2026 – Nutzerentscheidung: Für A3b kein separates/isoliertes WLAN und kein Verzicht auf Internetzugang voraussetzen. Normales Heim-WLAN; direkte private IPv4-Route und mTLS-/Pin-Prüfungen, UDP-Host-ICE, SDP-/RTCStats-Paarprüfung unverändert. Kein Standardnetz zulässig bei bestätigter WLAN-Route ohne konkurrierenden Mobilfunk; Mobilfunk im Hintergrund zulässig wenn WLAN Standardnetz. Anderes Standardnetz, VPN, Ethernet, weitere Internet-Netze und unbekannte konkurrierende Capabilities bleiben vorläufig gesperrt. Keine Garantie vollständiger nativer Socketbindung, keine echten Medien im Labor, kein externer ICE-Server. Netzwechsel abbrechen; vor echter Medienfreigabe getrennte Sicherheitsprüfung. Alpha 6, PR #49; Ursache des bisherigen A3b-Fehlers weiterhin nicht sicher nachgewiesen. Geräteprüfung offen.

### Gemeinsamer Pi–Android-Gerätetest (10.12.2026; Stand 11.12.2026)

Die lokale GStreamer-Empfängeranalyse auf dem Raspberry Pi wurde auf Nutzerwunsch eingestellt. PR #47 enthält den separat CI-geprüften RTP-Caps-Fix; die erneute Bestätigung auf Pi/arm64 bleibt offen. Der direkte Pi–Android-Test nutzt ausschließlich synthetische D10a-Medien und mTLS. Kein D10b-/IPC- oder Encoderwechsel.

Der Runner `child-client/scripts/test_android_a3b.sh` (check/run) nutzt die vorhandene /opt/babycam/venv, explizite Labor-PKI, aktuelle Smartphone-IPv4 und optional das WLAN-Interface (Standard wlan0). Vorprüfung: private IPv4-Adressen, direkte Route über WLAN mit zur PKI passender Quell-IP, TLS-Konfiguration (kein Handshake), Sender-Plugin-Verfügbarkeit und Modulherkunft/Hashes. Keine Prüfung des gesamten Netzes oder der Android-Routen im Voraus. Kein root, keine automatische Installation/PKI-Erzeugung, keine Änderungen an Konfiguration oder Firewall, keine Aufzeichnung. Log im Benutzer-Home babycam-A3b.*.log; Exitcode des Senders bleibt erhalten. Andere Babycam-/WSS-Prozesse vor dem Test stoppen. Vorhandene ausschließlich diesem Pi zugeordnete PKI bevorzugen. Kein separates WLAN, kein Verzicht auf Internetzugang. VPN aus; Mobilfunk bei WLAN als Standardnetz zulässig.

App: vorhandene Laboridentität verwenden bzw. bei Bedarf ausschließlich die drei Client-Importdateien importieren; WSS-Server / Adressen → Pi-Adresse speichern. Überwachung gestoppt lassen; Diagnose → A3b – synthetischer Medienempfang (15 s) → provisionierten Sender innerhalb von 60 s ab Warteanzeige wählen. App im Vordergrund lassen. Ergebnis und Runner-Log erfassen, keine Schlüssel/SDP. Zwei erfolgreiche Versuche empfohlen, Fehlerfälle anschließend gezielt; A3b zeigt noch kein Livebild. Hörbarkeit separat prüfen. D10b und A3c folgen nach Geräteverbindungsprüfung, keine Produktfreigabe.

### Synchronisierter Kinderclient ohne Git-Checkout

Nutzerworkflow: Repository auf PC aktualisieren, ausschließlich child-client auf Pi synchronisieren. Der A3b-Runner löst den Pfad relativ zu seinem eigenen Ordner auf, benötigt weder Git noch simulator/ auf dem Pi und verwendet die kopierten, unveränderten Labormodule unter scripts/a3b_support/lab. Diese sind ein temporärer bytegleicher Spiegel der fünf Simulator-Labormodule (__init__, protocol, security, pki, webrtc_sender); Paritätstest im vollständigen Repo, keine getrennte Weiterentwicklung. Simulator bleibt maßgebliche Quelle; Änderungen an diesen Dateien müssen den Spiegel aktualisieren. Ruff-Ausnahme ausschließlich für den unverändert gespiegelten Unterordner, bestehende Prüfungen sonst unverändert. Kein Eingriff in Produktmodule oder Zertifikate. Aus dem synchronisierten child-client-Ordner:

```bash
# Falls neue exklusive Labor-PKI erforderlich (Adresse anpassen):
PYTHONPATH="$PWD/scripts/a3b_support:$PWD/src" /opt/babycam/venv/bin/python -m lab.pki --out "$HOME/babycam-a3b" --bind "$PI_IP" --port 8443 --no-mdns
# Vorprüfung / Sender:
bash scripts/test_android_a3b.sh check "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP"
bash scripts/test_android_a3b.sh run "$HOME/babycam-a3b/server-1/config.json" "$PHONE_IP"
```

Kein git/pip auf Pi nötig. Log enthält Modulhashes und optional Git-Revision nur bei vollständigem Checkout. Bestehende Labor-PKI bevorzugen, wenn exklusiv für Pi provisioniert. Normales vertrauenswürdiges Heim-WLAN mit Internetzugang ist zulässig; VPN aus, direkte Erreichbarkeit erforderlich. Nur synthetischer Test; keine Produktfreigabe.

Bei einem neuen PKCS12-Importfehler mit cryptography 43.0.0 steht zusätzlich der inzwischen auf main vorhandene lokale OpenSSL-Repack-Helper `scripts/repack_lab_identity.py` zur Verfügung (bestehende Identität bleibt erhalten; siehe ANDROID_LAB_IDENTITY.md). Bereits erfolgreich importierte Identitäten nicht ersetzen.

10.12.2026 – Gerätebefund A3b: Nutzer bestätigt GrapheneOS-Netzwerkberechtigung war ausgeschaltet; nach Freigabe WIFI_SELECTION überwunden. Pi-Log babycam-A3b.l4mHN73L.log: Python 3.13.5, cryptography 43.0.0, GStreamer 1.26.2, Vorprüfung OK, TCP-Warteanzeige, LabError, Exit 1. Android meldet mTLS (SSLHandshakeException). Kein bestätigter Handshake oder Medienempfang. Plausible Ursache: tatsächliche Smartphone-IP weicht vom Startparameter ab (Ablehnung vor TLS); alternative Ursachen ALPN oder andere Fehler noch offen. Sender und bytegleicher Spiegel erhalten feste Phasen-/TLS-Diagnose, keine Adressen, Schlüssel, SDP oder Rohfehler. Keine Änderung der Zulassung oder Zertifikate. Normales Heim-WLAN gemäß Nutzerentscheidung; kein isoliertes WLAN erforderlich. Aktuelle Smartphone-IPv4 prüfen, Runner mit check/run aus child-client verwenden. Kein App-Update für diese Senderdiagnose erforderlich. Erneute Geräteprüfung offen.

Nachfolgende Gerätebefunde (10.12.2026): TCP, mTLS, ALPN, Client-Pin und SDP-Offer auf Pi bestätigt; wiederholte Abbrüche bei Android-SDP-Answer/NO_CANDIDATES. Alpha 9 Vergleichsdiagnose zeigt 0/0/0 Kandidatencallbacks/SDP/WLAN-UDP-Host mit bisheriger Maske, 3/3/2 ohne Maske mit Monitor, 3/3/1 ohne Maske ohne Monitor. Alpha 10 (PR #53, inzwischen in main) nutzt die Variante mit Monitor und filtert die eigene veröffentlichte Answer auf die bestätigte WLAN-IPv4. Keine vollständige native Socketbindung und noch kein bestätigter gemeinsamer Medienempfang aus diesen Befunden. Die wiederkehrenden GObject-Cleanup-Warnungen auf Pi bleiben separat offen. Aktuelle Details und Sicherheitsgrenzen in ANDROID_A3B_MEDIA_LAB.md.

PR #48: ursprünglicher Stand bf49bc0, Push-CI 48631738423 (Simulator), 48631738427 (Python), 48631738431 (WebRTC lab) und 48631738418 (Android) erfolgreich. Der Runner und die redigierte Senderdiagnose wurden auf dem Pi genutzt; A3b als Gesamttest bleibt offen. Beim Abgleich am 11.12.2026 bleiben Code, Runner, Spiegel und Tests unverändert. Neuere Android- und Sicherheitsdokumentation aus main bleibt erhalten.
