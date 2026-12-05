# Relay GHCR – Entwicklungsimages

Kein Produktivrelease. Nur Laborbetrieb. Workflow: .github/workflows/relay-publish.yml.

## Veröffentlichung

Nach Merge auf main: GitHub → Actions → Relay GHCR → Run workflow → main auswählen.
Das Kontrollkästchen publish ist standardmäßig aus (nur Build/Test). Erst bewusst aktivieren,
um das private GHCR-Paket zu veröffentlichen. Keine zusätzlichen Secrets: GITHUB_TOKEN mit
packages: write ausschließlich im Publish-Job. Paket-Sichtbarkeit und Repository-Zugriff
nach dem ersten Upload prüfen; nicht öffentlich schalten.

AMD64 und ARM64 werden auf nativen GitHub-Runnern gebaut und mit Unit-, Smoke- und TURN-
Integrationstests geprüft. Beide exportieren das getestete Image samt Image-ID und SHA-256-
Prüfsummen als temporäre Actions-Artefakte (7 Tage). Publish lädt diese ohne Neubau,
prüft Image-ID, Architektur und Commit-Label, pusht die architekturspezifischen Images
mit eindeutigen Run-Tags und erstellt einen Multiarch-Index. Erst nach Indexprüfung
wird edge gesetzt; Digest-Gleichheit wird geprüft. Run-Tags bleiben zur Diagnose erhalten.
Ein Fehler kann bereits hochgeladene Run-Tags zurücklassen. SHA-Tags sind Konvention,
keine technisch unveränderlichen Tags; für Rollback den Digest verwenden.
Actions-Runner müssen verfügbar sein (private Repositories können Minuten verbrauchen).

## Bezug

```bash
docker login ghcr.io -u DEIN_GITHUB_LOGIN
docker pull ghcr.io/mmue90/better-baby-cam-relay:edge
docker buildx imagetools inspect ghcr.io/mmue90/better-baby-cam-relay:edge
```

Private Pakete: PAT classic mit read:packages und tatsächlichem Paket-Lesezugriff;
Token am Passwortprompt eingeben, nicht in Skripten speichern. Tags: edge, sha-<Commit>,
build-<Run-ID>-<Attempt>-<Arch>. Der Workflow schreibt den Multiarch-Digest in die
Job-Zusammenfassung. Für feste Installation Compose-Image auf image@sha256:... setzen.
Kein automatisches Deployment; Konfiguration und Firewall siehe README.md.

## Grenzen

Keine vollständige SBOM/CVE-Freigabe, keine Signatur/Attestierung, keine garantierte
Reproduzierbarkeit der Debian-Pakete. Registry-Schreibpfad erst beim autorisierten
manuellen Lauf tatsächlich geprüft. ARM64-Runner sind keine Zielhardware.
Keine Internetfreigabe oder Verwendung realer Kinderdaten.
