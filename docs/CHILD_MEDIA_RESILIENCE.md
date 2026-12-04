# Fehlertoleranter Medienbetrieb – Architekturänderung (04.12.2026)

Status: Nutzeranforderung bestätigt (R20); technischer Entwurf; lokale Fehlerdomänen Stufe 1 implementiert, Software-CI bestanden, Zielhardwaretest noch offen. Grundlage feature/child-av. Der bisherige Audio-EOF-Test belegt die Erkennung und Gesamtabschaltung in IPC v2, nicht das neue Verhalten. Vor Opus/WebRTC umsetzen und erneut testen.

## Ziel und Grenzen

Ein isolierter Ausfall von Audio oder Video darf den jeweils gesunden Medienpfad nicht beenden. Fehler sichtbar und akustisch am Elternclient melden, nie READY bei Teilausfall. Vorgeschlagene Rückfallstrategie: bei bestätigtem Ausfall einer Quelle, Analyse oder eines Encoders dauerhaft das andere verfügbare Medium an einen autorisierten, verbundenen Empfänger übertragen; nicht allein auf verbleibende Ereigniserkennung verlassen. Das ist eine Ausnahme zu R10, keine Änderung der normalen Ereignissteuerung. Keine Aufzeichnung. Keine Übertragung ohne aktuelle Freigabe, auch im Fehlerfall. Lokale Erkennung soweit möglich bei Verbindungsverlust fortführen. Beide Medien ausgefallen oder gemeinsam genutzte Infrastruktur unsicher/unbrauchbar: keine Medienfreigabe, Fehler melden; IPC/Status soweit funktionsfähig erhalten. Elektrische/thermische Schutzabschaltung und Nutzer-Stop haben Vorrang.

## Zustandsmodell und Steuerung (Vorschlag)

Getrennt je Medienpfad: Quelle, Analyse und Encoder, Fortschrittsalter, Fehlerursache, Generation des Wiederanlaufs. Zustände STARTING/HEALTHY/FAILED/RECOVERING; Encoder OFF/STARTING/ACTIVE/STOPPING/FAILED separat. Unbekannte oder veraltete Zustände nie als gesund behandeln. Fehlende Ereigniswerte null, nicht false. Ein Encoder in regulärem Standby ist kein Fehler. Quelle und Analyse getrennt bewerten: bei Ausfall nur der Analyse kann ein nachweislich gültiger Encoderpfad weiterhin senden; kontinuierlicher Rückfall auch bei fehlender Analyse. Encoderfehler nicht mit Kamera-/Mikrofonausfall gleichsetzen. Gesamtzustand MONITORING bei beiden vollständigen Pfaden, DEGRADED bei mindestens einem übertragungsfähigen Pfad und bestätigtem Teilfehler (oder fehlender Ereignisanalyse), FAILED wenn keiner übertragungsfähig bzw. gemeinsamer fataler Fehler. Initialisierung separat anzeigen, keine künstliche READY-Meldung; READY auf Systemebene nur mit beiden gesunden Pfaden und autorisierter Sitzung. Übertragungszustände separat. Unabhängige Freigaben video_requested/audio_requested, vom Media-Prozess zusätzlich gegen eigene frische Pfadzustände prüfen. Bei Teilausfall gesunden laufenden Encoder nicht neu starten; im Standby gesundes Medium automatisch starten (vorgeschlagen), solange autorisierte Sitzung und gültige Lease bestehen. Bei Fehlerende mindestens vollständige Reinitialisierung, frische gültige Daten und bestätigter Encoderfortschritt sofern aktiv; dann automatisch zurück in Normalbetrieb mit neuem Ereignisnachlauf (30 s als Vorschlag), kein ungeprüftes Löschen der Fehlermeldung. Rückfallmodus bleibt auch nach Quittierung aktiv. Begrenzte unabhängige Wiederanlaufversuche mit Backoff, keine Neustartschleife; bei blockierenden Hardwarezugriffen Isolation und Watchdog erforderlich, Grenzen eines gemeinsamen Prozesses beachten.

## Umsetzung

1. MediaHealth und Hardware-Lebenszyklen auf getrennte Fehlerdomänen umbauen. Kameraöffnung darf Audio nicht verhindern und umgekehrt. Audio-Worker-EOF, Timeout, konstante Daten sowie Kamera-/Analyse-/Encoderfehler pfadspezifisch melden. Keine Ausnahme des bereits fehlgeschlagenen Workers, die den gesunden Pfad beendet; Cleanup-Fehler weiterhin melden. Kein globaler Neustart bei isoliertem Fehler; gemeinsame Fehler separat.
2. IPC v3 als Vorschlag: versioniertes striktes Schema mit beiden Pfadstatus, Fehlergründen, Fortschrittsaltern, unabhängigen Freigaben, Generationen und vollständigem Zustandsabgleich. v1/v2 historische Labormodi unverändert bzw. ausdrücklich getrennt, kein stilles Downgrade. Gemeinsame Sicherheitsgrenzen (UID, Socket, Sequenz, Lease) bleiben. Frische je Pfad plus Statusalter prüfen; abgelaufene Lease widerruft beide Freigaben. Core entscheidet normalen ODER-Nachlauf und Rückfall. Fehlende/alte Daten dürfen niemals zu einer Freigabe führen.
3. GStreamer/Opus: Audioaufnahme und Opus unabhängig von Video. In der bisherigen arecord-Laborstufe nur Videoencoding vorhanden, deshalb Audio-only zunächst lokale Analyse nachweisen; tatsächliches Audioencoding erst mit Opus. Pipeline-Busfehler dem betroffenen Pfad zuordnen, gemeinsame Fehler nicht als isoliert behandeln. Kein globaler Pipeline-Reset für isolierten Fehler, keine Wiederverwendung alter PCM-/Videopuffer. WebRTC möglichst Sitzung und gesunden Track erhalten; Wiederanlauf mit frischen Zeitstempeln/IDR; Peer-Authentifizierung und DTLS-SRTP unverändert, Interop prüfen.
4. Elternclient/App: unabhängige Anzeige von Verbindung, Quelle/Analyse und empfangenem Track, unmittelbare Fehlerstatusmeldung plus lokale Alarmierung (auch bei intaktem Heartbeat). Fehlerhafte Audioquelle nicht als bloße Stille darstellen, fehlerhaftes Video nicht als eingefrorenes Livebild. Gesunden Track weiter abspielen. Warnung bei Teilfehler, dringender Alarm bei Totalausfall; Quittierung nur Ton zeitlich begrenzt, Fehlerstatus bleibt. Alarm bei Wiederanlauf erst nach validierter Wiederherstellung auflösen. Empfänger prüft selbst erwartete Medienfortschritte und zeigt Empfangsfehler getrennt an.

## Abnahme (offen)

T07/T08/T17/T19/T22 und R20: Audioausfall bei aktivem Video (SIGTERM an arecord, danach auch blockierte Quelle, ungültige Daten), Audioausfall bei Standby (Video startet ohne Bewegung), Kameraausfall bei aktivem Audio und Standby (Audio bleibt/ startet, zunächst Analyse, später Opus), Ausfälle beim Start, Analyse-/Encoderfehler getrennt, beide Quellen ausgefallen, Reconnect mit Teilfehler, unabhängiger Wiederanlauf und wiederholte Fehler. Keine Unterbrechung bzw. kein Neustart des gesunden Encoders aufgrund des isolierten Fehlers, Fortschrittszähler und PTS prüfen; Fehlerstatus/Alarm innerhalb der jeweiligen Zielzeit messen (T17 lokal <=3 s, Elternclient separat). Bei IPC-/Autorisierungsverlust beide Freigaben aus, auch DEGRADED. Keine Aufzeichnung oder unautorisierte Übertragung. Ressourcen/Akkulaufzeit im Dauerstream, 72-h-Test, blockierende Hardwareoperationen und gemeinsame Fehlerdomänen prüfen. Physische Mikrofonfunktion nicht allein aus Datenfluss ableiten. Kein Einsatz am Kind vor Abnahme.

Die nächste Implementierung soll zunächst die fehlertolerante lokale AV-Laufzeit und IPC v3 absichern, anschließend Opus in derselben Fehlerarchitektur integrieren. Keine Hardwareänderung oder Betriebsfreigabe.

## Implementierungsstufe 1 – getrennte lokale Fehlerdomänen

Expliziter neuer Modus `babycam-media --lab-resilience`. Ein Prozess, getrennte Threads und Gesundheitsobjekte: VideoDomain besitzt Kamera, Motion-Worker und H.264-Controller exklusiv in ihrem Steuerthread, AudioWorker besitzt ALSA und VOX mit eigenem AudioDomain-Status. Kein gemeinsames Kamera-Kontextmanagement mehr in diesem Modus. Die bisherigen --lab-av/IPC-v2, --lab-ipc/v1 und übrigen Modi bleiben unverändert. Kamera-, Encoder-, Motion- und VOX-Algorithmen unverändert. Picamera2 0.3.39 im eigenen Steuerthread auf Zielhardware erneut prüfen; keine Garantie gegen native Blockaden/GIL, Prozessabsturz oder gemeinsame Strom-/Kernel-/Speicherfehler.

DomainPolicy verknüpft zwei unabhängig frische Zustände MONITORING/STARTING/FAILED. Beide MONITORING: normale ODER-Ereignissteuerung mit 30-s-Nachlauf. Ein FAILED und anderer MONITORING: DEGRADED, kontinuierliche Anforderung ausschließlich des gesunden Pfads. Solange gesunder Pfad noch initialisiert: STARTING mit explizitem Fehlergrund, keine Freigabe. Beide FAILED: keine Anforderung, Testende Exit 1. Keine Rückkehr aus verriegeltem Fehler in dieser Stufe; Neustartversuche folgen separat. Die Kamera-Gesundheit verwendet den bestehenden MediaHealth ohne audio_required; AudioDomain prüft tatsächliche Audioanalyseabschlüsse, Stale/Gaps >1 s, Initialisierung und Reset, verriegelt den Fehler und unterdrückt alte Ereignisse. Fehler nur innerhalb einer der zwei Domänen; feinere Trennung Quelle/Analyse/Encoder innerhalb einer Domäne bleibt offen (z.B. Motion-Fehler stoppt derzeit den Videopfad). Der AudioWorker kann unabhängig gestoppt werden, bekannter Fehler wird beim neuen Cleanup nicht erneut geworfen, Timeout bleibt Fehler. Video-Fehler führen zur Bereinigung des Video-Threads, Audio bleibt aktiv. Bei Audiofehler wird nicht auf Audio-Cleanup gewartet, Video läuft weiter bzw. startet. Beide Stopps zuerst anfordern, bounded Join je 6 s beim Testende. Tatsächlicher Cleanup-Fehler bleibt sichtbar. Keine automatische Wiederherstellung, keine IPC-v3- oder Netzwerkfreigabe. Kurze lokale Video-Laborfreigabe 0,5 s, erneuert etwa alle 50 ms; keine Sicherheitsautorisierung, keine garantierte physische Abschaltzeit. Audio_requested ist nur logische Anforderung (Audioanalyse läuft unabhängig, kein Audioencoder). H.264 und PCM werden verworfen. Testende bei beobachtetem Fehler Exit 1 auch bei erfolgreichem Rückfall. Keine READY-Anzeige.

## Zielhardwaretests Stufe 1 (offen)

Windows (Repository): git fetch origin; git switch feature/child-media-resilience; git pull --ff-only; scp -r child-client babycam@babycam-child-01.local:~/
Pi: sudo bash ~/child-client/scripts/install.sh; /opt/babycam/venv/bin/babycam-media --check-config
Keine gleichzeitigen bisherigen Labormodi, Core oder arecord-Aufnahmen. Keine Medienaufzeichnung; nur Textlogs. Keine Änderung der I²S-Konfiguration. Jeder Test mit neuem Prozess, ruhige Szene beim Start. Test A (Audiofehler bei aktivem H.264):

    set -o pipefail
    timeout --kill-after=5s 110s /opt/babycam/venv/bin/babycam-media --lab-resilience --duration 90 2>&1 | tee ~/babycam-resilience-audio-active.log
    echo "Media Exit-Code: $?"

Nach MONITORING per Sprache/Bewegung Encoder ACTIVE auslösen, in zweitem Terminal PID eindeutig ermitteln:

    ps -ww -o pid,ppid,args -C arecord

PID/PPID mit laufendem Labormedienprozess abgleichen; AUDIO_PID auf die aktuell geprüfte Zahl setzen (Beispiel 1592, nicht blind übernehmen). Dann:

    date -Ins
    kill -TERM "$AUDIO_PID"
    echo "Kill Exit-Code: $?"

Mindestens 35 s nach Ausfall weiterlaufen lassen (über den bisherigen Nachlauf hinaus). Erwartet DEGRADED, audio=FAILED, video=MONITORING, video_requested=True, audio_requested=False; encoder=ACTIVE, derselbe cycle, Frames und Kameraanalysen wachsen, keine alte Audioereignisfreigabe. Am Testende OFF, Exit 1 (Teilausfall). Test B analog mit neuem Prozess und eigener Logdatei babycam-resilience-audio-idle.log; in ruhiger Szene bei encoder=OFF (kein offener Nachlauf) arecord beenden. Video muss automatisch starten und dauerhaft aktiv bleiben.

Test C (kontrollierte Video-Fehlerinjektion während laufender Audioanalyse, keine physische Kameratrennung):

    set -o pipefail
    timeout --kill-after=5s 80s /opt/babycam/venv/bin/babycam-media --lab-resilience --duration 60 --lab-fail-video-after 20 2>&1 | tee ~/babycam-resilience-video.log
    echo "Media Exit-Code: $?"

Zwischen 10–15 s Encoder mit Sprache/Bewegung aktivieren. Nach 20 s explizite LABOR-FEHLERINJEKTION; video_reason=lab_injected_video_fault, video=FAILED, audio=MONITORING, video_requested=False, audio_requested=True. Encoder OFF, Kamera geschlossen, Audio-Blöcke weiter ca. 50/s, neue Geräusche nach Fehler erkennbar. Exit 1. Kein Nachweis physischer Kamerafehler oder tatsächlicher Opus-Übertragung. Test D ohne Fehler, gleiche Laufzeit, normale ODER-Steuerung und Exit 0. Weitere Tests: fehlende Kamera beim Start (nur stromlos Hardware ändern), Audio-Timeout, gleichzeitiger Ausfall, Ressourcen/Zeiten. IPC v3, Wiederanlauf, getrennte Analyse-/Encoderfehler und Elternclientalarm folgen. Keine Betriebsfreigabe.

## Software-CI Stufe 1

CI 47326439216 zum Code-/Testcommit 55ed2103: je 130/130 Tests unter Python 3.11 und 3.13 (8,45/8,62 s), Ruff-Lint bestanden, 52/52 Dateien korrekt formatiert. 16 zusätzliche Tests gegenüber AV-Basis (114). Synthetische Quellen, echte Worker-Threads, bestehender StreamController mit simuliertem Encoder: gesunden Videozyklus bei Audiofehler erhalten, Start aus OFF im Rückfall, Kamera-Startfehler und Audiofortschritt, Video-Fehlerinjektion während Encoding, Totalausfall, Zustandsentscheidung, Audio-Stale/Reset, CLI und Cleanup. Initiale Lint-/Formatbefunde behoben; Prüfregeln unverändert. Keine Zielhardware/echte Audio- oder Videokodierung in diesen neuen Tests nachgewiesen. PR #26 weiterhin Entwurf; kein Merge/Deployment. Zielhardwaretest und R20-Gesamtabnahme offen.
