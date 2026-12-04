# Android-Verteilung über GitHub Releases

Stand 01.12.2026. Nutzerentscheidung D16: APK direkt über GitHub Releases, kein Google Play erforderlich. Der erste Labor-Prerelease android-v0.1.0-alpha.1 wurde veröffentlicht. Signier-Secrets sind laut Nutzer eingerichtet.

## Einmalige Vorbereitung

Für Labor-Releases separate Application-ID io.github.mmue90.betterbabycam.prototype und eigenen PKCS12-Signierschlüssel verwenden. Den Schlüssel lokal generieren, verschlüsselt und offline sichern; Verlust verhindert Updates unter derselben App-ID. Kein Schlüssel oder Passwort im Repository, Chat, Workflow-Log oder APK-Asset. JDK 17:

```bash
keytool -genkeypair -keystore better-baby-cam-lab.p12 -storetype PKCS12 -alias babycam-lab -keyalg RSA -keysize 3072 -validity 10000
```

Passwörter interaktiv vergeben. PKCS12 nutzt üblicherweise dasselbe Schlüssel- und Store-Passwort. Bei Bedarf Base64 lokal erzeugen (enthält den privaten Schlüssel, nicht öffentlich teilen):

```bash
base64 -w 0 better-baby-cam-lab.p12
```

Windows PowerShell: [Convert]::ToBase64String([IO.File]::ReadAllBytes((Resolve-Path .\better-baby-cam-lab.p12).Path))

Unter Repository → Settings → Secrets and variables → Actions → New repository secret vier Werte hinterlegen:

| Name | Wert |
|---|---|
| ANDROID_KEYSTORE_BASE64 | Base64 des PKCS12-Keystores |
| ANDROID_KEYSTORE_PASSWORD | Store-Passwort |
| ANDROID_KEY_ALIAS | babycam-lab |
| ANDROID_KEY_PASSWORD | Schlüsselpasswort (bei PKCS12 i. d. R. gleich) |

Secrets nur im Release-Build-Schritt auf main, temporäre Datei unter RUNNER_TEMP mit restriktiven Rechten und Bereinigung. Repository-/Actions-Schreibrechte und Vertrauensgrenzen prüfen; keine unreviewten Workflows mit Schlüsseln ausführen. Für spätere Produktions-App separater Schlüssel und Security-Review.

## Erster Release und Updates

1. Aufgabenbranch prüfen und PR nach main übernehmen (Nutzerfreigabe).
2. Android-CI prüfen. Mit dem Debug-Artefakt reale Geräte-Tests durchführen; kein Gerät als zuverlässig freigeben, solange T38/T30 offen sind.
3. Secrets konfigurieren. Actions → Android GitHub prerelease → Run workflow auf main. Nur manuelle Ausführung, kein automatisches Release aus PRs.
4. Workflow führt Unit-Tests/Lint aus, baut signierte Release-APK, prüft APK-Signatur mit apksigner und erstellt SHA-256-Datei. Bei Fehler keine Veröffentlichung. Erst dann entsteht ein neues GitHub-Prerelease mit APK und Prüfsumme; alpha.1 ist bereits veröffentlicht.
5. Für Updates prototypeVersion und prototypeVersionCode in mobile-app/android/gradle.properties erhöhen; gleicher Schlüssel und App-ID. Keine bestehenden Tags/Releases überschreiben. APK-Signatur identisch; Debug-Variante ist separat installierbar.

Die APK liegt direkt unter https://github.com/mmue90/better-baby-cam/releases (nach Veröffentlichung). Privates Repository bedeutet Zugriff nur für berechtigte GitHub-Nutzer. APK auf dem Smartphone herunterladen und öffnen; Android fragt ggf. nach Erlaubnis zur Installation unbekannter Apps für den Browser/Dateimanager. Diese Erlaubnis nach Installation wieder entziehen. Kein In-App-Updater, keine Netzwerkberechtigung, keine Play-Dienste. Prüfsumme auf vertrauenswürdigem Weg kontrollieren, z. B. sha256sum -c oder PowerShell Get-FileHash -Algorithm SHA256. SHA-256 ergänzt, ersetzt aber nicht die APK-Signatur.

CI-Debug-Artefakt ist lediglich Entwicklungsbuild mit wechselndem CI-Debugschlüssel; nicht als reguläres Release verteilen. Für wiederholte Smartphone-Tests den separaten [dauerhaft signierten Debug-Workflow](ANDROID_DEBUG_SIGNING.md) verwenden. Kein Release ohne Nutzerfreigabe. Kein Einsatz am Kind vor dokumentierter Validierung.

Falls die Veröffentlichung nach erfolgreicher Tag-Erstellung abbricht, bleibt der Tag bestehen; Fehler prüfen und den Release manuell am verifizierten Commit vervollständigen oder die nächste Version verwenden. Keine Tags überschreiben.
