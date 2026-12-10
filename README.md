# WLAN-Videobabyfon -- Eigenentwicklung

Konzeptstand 0.2.2-dev | Softwaregrundgerüst 0.2.0-dev | Laborentwicklung

Ziel: sicheres, kostengünstiges WLAN-Babyfon mit Kinderclient, dediziertem Elternclient und optionaler App. Kein medizinisches Überwachungsgerät. Kein Einsatz als alleinige Überwachung vor erfolgreicher Validierung.

## Dokumentenindex

-   docs/REQUIREMENTS.md: verbindliche Anforderungen; [Android-UI-Anforderungen](docs/APP_REQUIREMENTS.md)
-   docs/ARCHITECTURE.md: System- und Softwareentwurf
-   [Android-Konzept](docs/ANDROID_CLIENT.md) / [Android-Testplan](docs/ANDROID_TESTPLAN.md) / [Android-Testresultate](docs/ANDROID_TESTRESULTS.md) / [Sichere Netzwerkkommunikation Alpha 2](docs/NETWORK_SECURITY_ALPHA2.md) / [Android-Laboridentität](docs/ANDROID_LAB_IDENTITY.md) / [Android-WSS-Labor](docs/ANDROID_NETWORK.md) / [Laborprototyp](mobile-app/android/README.md) / [GitHub-APK-Verteilung](docs/ANDROID_RELEASE.md)
-   docs/hardware/BOM_KINDERCLIENT.csv / docs/hardware/BOM_ELTERNCLIENT.csv: Stücklisten
-   docs/GPIO_MAPPING.md: vorgeschlagene Pinbelegung
-   docs/PROTOCOL.md / docs/SECURITY.md: Schnittstellen und Sicherheitsentwurf
-   docs/DECISIONS.md: Entscheidungsregister
-   docs/ROADMAP.md / docs/TODO.md: Planung und offene Aufgaben
-   docs/TESTPLAN.md: Abnahmekriterien
-   CHANGELOG.md: Versionshistorie

Status: Anforderungen verbindlich; D02 (USV und Direktmontage), D11 (arm64) und D12 (Imager + Bash) und D16 (GitHub-APK-Verteilung) beschlossen, mechanische und elektrische Validierung offen; übrige technische Lösungen vorgeschlagen; Grundinstallationsskript implementiert, Zielhardwaretests offen. Bei Widersprüchen gelten die Anforderungen vor dem Entwurf. Änderungen an Schnittstellen in allen betroffenen Dateien nachführen. IDs nicht wiederverwenden. Preise sind Schätzwerte, keine aktuellen Angebote.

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

Die Einstiegspunkte melden ohne --version einen nicht implementierten Dienst und beenden sich mit Fehlercode. Keine Hardwarezugriffe, keine Netzwerkverbindung, kein automatisches Deployment. Siehe [Entwicklungsanleitung](docs/DEVELOPMENT.md) und [AGENTS.md](AGENTS.md).

## Raspberry Pi einrichten

Verbindliche Auswahl: Raspberry Pi OS Lite (64 Bit). Nach Imager und SSH das [Installationsverfahren](docs/INSTALLATION.md) verwenden. Der Laborprototyp ist noch kein funktionsfähiges Babyfon.

## Externer Relay

Erster Implementierungsentwurf unter [server/](server/README.md) für WSS-Rendezvous und coturn, mit Docker Compose und manuellem GHCR-Workflow. Nicht produktionsfreigegeben; der lokale Simulator bleibt getrennt.

## Lizenzen

Eigener Softwarecode: [GPL-3.0-or-later](LICENSE), eigener Relay-/Signaling-Server: [AGPL-3.0-or-later](server/LICENSE), eigene Dokumentation: [CC-BY-SA-4.0](docs/LICENSE). Kommerzielle Nutzung ist nach den Lizenzbedingungen erlaubt. Geltungsbereich und Rechteinhaber: [COPYRIGHT.md](COPYRIGHT.md), Fremdkomponenten: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), Prüf- und Weitergabepflichten: [Lizenzkonzept](docs/LICENSING.md). Mitwirkung: [CONTRIBUTING.md](CONTRIBUTING.md). Keine Sicherheits- oder Patentfreigabe.
