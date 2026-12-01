# WLAN-Videobabyfon -- Eigenentwicklung

Konzeptstand 0.2.2-dev | Softwaregrundgerüst 0.2.0-dev | Laborentwicklung

Ziel: sicheres, kostengünstiges WLAN-Babyfon mit Kinderclient, dediziertem Elternclient und optionaler App. Kein medizinisches Überwachungsgerät. Kein Einsatz als alleinige Überwachung vor erfolgreicher Validierung.

## Dokumentenindex

-   docs/REQUIREMENTS.md: verbindliche Anforderungen
-   docs/ARCHITECTURE.md: System- und Softwareentwurf
-   [Android-Konzept](docs/ANDROID_CLIENT.md) / [Android-Testplan](docs/ANDROID_TESTPLAN.md) / [Laborprototyp](mobile-app/android/README.md) / [GitHub-APK-Verteilung](docs/ANDROID_RELEASE.md)
-   docs/hardware/BOM_KINDERCLIENT.csv / docs/hardware/BOM_ELTERNCLIENT.csv: Stücklisten
-   docs/GPIO_MAPPING.md: vorgeschlagene Pinbelegung
-   docs/PROTOCOL.md / docs/SECURITY.md: Schnittstellen und Sicherheitsentwurf
-   docs/DECISIONS.md: Entscheidungsregister
-   docs/ROADMAP.md / docs/TODO.md: Planung und offene Aufgaben
-   docs/TESTPLAN.md: Abnahmekriterien
-   CHANGELOG.md: Versionshistorie

Status: Anforderungen verbindlich; D02 (USV und Direktmontage) beschlossen, mechanische und elektrische Validierung offen; übrige technische Lösungen vorgeschlagen; nichts als implementiert oder getestet bestätigt. Bei Widersprüchen gelten die Anforderungen vor dem Entwurf. Änderungen an Schnittstellen in allen betroffenen Dateien nachführen. IDs nicht wiederverwenden. Preise sind Schätzwerte, keine aktuellen Angebote.

## Entwicklung

Unter Linux/WSL im Repository-Stamm:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e './child-client[dev]'
python -m pytest child-client/tests
ruff check child-client
ruff format --check child-client
babycam-core --version
babycam-media --version
```

Die Einstiegspunkte melden ohne --version einen nicht implementierten Dienst und beenden sich mit Fehlercode. Keine Hardwarezugriffe, keine Netzwerkverbindung, kein Deployment. Siehe [Entwicklungsanleitung](docs/DEVELOPMENT.md) und [AGENTS.md](AGENTS.md).
