# Relay GHCR – Entwicklungsimages

Kein Produktivrelease. Nur Laborbetrieb. Workflow: .github/workflows/relay-publish.yml.

## Veröffentlichung

Nach Merge auf main: GitHub → Actions → Relay GHCR → Run workflow → main auswählen.
Das Kontrollkästchen publish ist standardmäßig aus (nur Build/Test). Erst bewusst aktivieren,
um das private GHCR-Paket zu veröffentlichen. Keine zusätzlichen Secrets: GITHUB_TOKEN mit
packages: write ausschließlich im Publish-Job. Paket-Sichtbarkeit und Repository-Zugriff
nach dem ersten Upload prüfen; nicht öffentlich schalten.

Nur linux/amd64 wird auf einem nativen x86-64-GitHub-Runner gebaut und mit Unit-, Smoke-
und TURN-Integrationstests geprüft (Nutzerentscheidung 05.12.2026). Das getestete Image
wird samt Image-ID und SHA-256-Prüfsummen als temporäres Actions-Artefakt exportiert (7 Tage).
Ein separater Verify-Job prüft den Artefakttransfer auch ohne Veröffentlichungsfreigabe.
Publish lädt und prüft das Artefakt erneut, pusht ohne Neubau zuerst den SHA-Tag,
prüft die Registry-Manifest-Konfigurations-ID und setzt danach edge. Beide Tags müssen
denselben Digest haben. Kein Multiarch-Index, keine QEMU-Emulation.
SHA-Tags sind Konvention, keine technisch unveränderlichen Tags; für Rollback den Digest verwenden.
Actions-Runner müssen verfügbar sein (private Repositories können Minuten verbrauchen).

## Bezug

```bash
docker login ghcr.io -u DEIN_GITHUB_LOGIN
docker pull ghcr.io/mmue90/better-baby-cam-relay:edge
docker buildx imagetools inspect ghcr.io/mmue90/better-baby-cam-relay:edge
```

Private Pakete: PAT classic mit read:packages und tatsächlichem Paket-Lesezugriff;
Token am Passwortprompt eingeben, nicht in Skripten speichern. Tags: edge, sha-<Commit>. Der Workflow schreibt den Image-Manifest-Digest in die
Job-Zusammenfassung. Für feste Installation Compose-Image auf image@sha256:... setzen.
Kein automatisches Deployment; Konfiguration und Firewall siehe README.md.

## Grenzen

Keine vollständige SBOM/CVE-Freigabe, keine Signatur/Attestierung, keine garantierte
Reproduzierbarkeit der Debian-Pakete. Registry-Schreibpfad erst beim autorisierten
manuellen Lauf tatsächlich geprüft. ARM64-Serverimages sind nicht vorgesehen.
Keine Internetfreigabe oder Verwendung realer Kinderdaten.
