# Dauerhaft signierte Android-Debug-APKs

Nutzerentscheidung 04.12.2026: wiederholte Smartphone-Testbuilds ohne Verlust der Einstellungen. Ergänzung zu D16; Release-Signatur und Versionsnummer bleiben unverändert. Kein Produktivbetrieb.

## Einmalige Einrichtung auf dem eigenen Rechner

JDK 17, PowerShell (oder Shell):

```powershell
keytool -genkeypair -keystore better-baby-cam-debug.p12 -storetype PKCS12 -alias babycam-debug -keyalg RSA -keysize 3072 -validity 10000
```

Starkes eigenes Passwort wählen, interaktiv eingeben. PKCS12 verwendet im Regelfall dasselbe Schlüssel- und Store-Passwort. Nicht den Release-Keystore oder Client-PKI-Schlüssel wiederverwenden. Debug-Keystore und Passwort verschlüsselt/offline sichern, nicht einchecken. Verlust des Schlüssels verhindert normale Updates der Debug-App.

Base64 direkt in die Zwischenablage (PowerShell):

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes((Resolve-Path .\better-baby-cam-debug.p12).Path)) | Set-Clipboard
```

Öffentlichen Zertifikatsfingerprint ermitteln:

```powershell
keytool -list -v -keystore better-baby-cam-debug.p12 -storetype PKCS12 -alias babycam-debug
```

Den SHA256-Zertifikatsfingerprint (nicht SHA1, nicht Datei-Hash des Keystores) kopieren, mit oder ohne Doppelpunkte.

## Geschützte GitHub-Environment

Settings → Environments → New environment → `android-debug-signing`. Deployment branches and tags: Selected branches and tags → ausschließlich Branch `main` hinzufügen. Keine Tags/Forks/PRs. Wo verfügbar zusätzliche Freigabe und main-Branchschutz nutzen. Bei privaten Repositories sind Environments/Branchregeln je nach GitHub-Tarif verfügbar (Pro/Team/Enterprise). Falls nicht verfügbar, keine ungeschützte Ablage der dauerhaften Signier-Secrets als Ersatz; lokale Signierung oder geeigneten Tarif verwenden.

Unter **Environment secrets** dieser Environment (nicht normale Repository-Secrets):

| Name | Wert |
|---|---|
| ANDROID_DEBUG_KEYSTORE_BASE64 | Base64 des Debug-PKCS12 |
| ANDROID_DEBUG_KEYSTORE_PASSWORD | Store-Passwort |
| ANDROID_DEBUG_KEY_ALIAS | babycam-debug |
| ANDROID_DEBUG_KEY_PASSWORD | Schlüsselpasswort (i. d. R. identisch) |

Unter **Environment variables**: `ANDROID_DEBUG_CERT_SHA256` = der oben ermittelte öffentliche SHA256-Zertifikatsfingerprint. Damit wird ein versehentlich anderer Schlüssel abgelehnt. Keine Geheimnisse im Chat, Logs oder Repository. Zwischenablage nach Einfügen löschen: `Set-Clipboard -Value ""`. Bestehende ANDROID_KEYSTORE_* Release-Secrets unverändert lassen.

## Wiederholte Testbuilds

1. PR prüfen/mergen, CI prüfen. Actions → **Android signed debug APK** → Run workflow → main. Workflow muss zunächst auf main existieren. Nicht den gewöhnlichen Android prototype CI-Download verwenden.
2. Build-Job führt Tests/Lint (inkl. Python-Interop) aus und erzeugt unsignierte Debug-APK. Separater Signierjob mit Environment-Zugriff lädt nur dieses Artefakt derselben Ausführung, signiert ohne Gradle mit SDK-apksigner und prüft Signatur, exakten SHA256-Zertifikatsfingerprint, App-ID, VersionCode und ZIP-Ausrichtung. Kein GitHub-Release/Tag. Bei Fehler keine installierbare signierte APK. Fehlgeschlagene Läufe vollständig neu starten (Re-run all jobs), nicht nur Signierjob.
3. Artefakt `better-baby-cam-lab-debug-signed-<versionCode>` herunterladen, ZIP entpacken; APK, .sha256 und signer-sha256.txt enthalten. Nicht das interne unsigned-Artefakt installieren. Prüfsumme vor Installation kontrollieren (Get-FileHash -Algorithm SHA256 bzw. sha256sum -c).
4. **Einmalig** die alte .debug-App mit wechselnder Signatur deinstallieren, nachdem Diagnoseexport und benötigte PKI-Originaldateien gesichert sind. Die veröffentlichte App ohne .debug nicht deinstallieren. Neue signierte Debug-App installieren, Laboridentität importieren, Einstellungen wiederherstellen.
5. Künftige signierte Debug-APKs desselben Workflows direkt als Update installieren. Gleiche App-ID, gleicher Schlüssel. VersionCode = 100000 + GitHub run_number, getrennt vom Release-VersionCode; Workflow nicht ohne Migrationsplanung umbenennen/neu erstellen. Einen älteren Lauf nicht über einen neueren installieren. Re-run derselben Ausführung behält VersionCode. Bei Schlüssel-/Fingerprintwechsel keine automatische Migration. Keine Garantie für Daten bei Deinstallation.

## CI / Geräteprüfung (T36)

Normale Push-/PR-CI baut weiterhin die gewöhnliche Debug-APK mit temporärem Gradle-Schlüssel. Zusätzlich wird der Signierpfad mit einem neu erzeugten Wegwerf-PKCS12 zweimal geprüft, Fingerprint-Gleichheit/Prüfsumme und Ablehnung eines falschen Pins getestet. Keine dauerhaften Secrets in dieser CI. Kein Wegwerf-Testschlüssel wird als Artefakt veröffentlicht. Das beweist nicht die tatsächliche Installation auf Android.

Gerätetest: signierten Build A installieren (einmalige Migration), PKI/IP/Alarmkategorie einrichten, Build B mit höherem VersionCode aus neuem Workflowlauf installieren, WSS-Verbindung und Einstellungen kontrollieren. Fingerprints beider Builds vergleichen. Erst danach T36-Debug-Teilprüfung bestanden melden. Der Release-Update-Test bleibt separat. 
