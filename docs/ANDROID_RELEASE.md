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
2. Android-CI prüfen. Für wiederholte Gerätetests den signierten Labor-Prerelease nutzen; Debug-Artefakte haben wechselnde Signaturen. Labor-Prerelease ist keine Produktfreigabe.
3. Secrets konfigurieren. Actions → Android GitHub prerelease → Run workflow auf main. Nur manuelle Ausführung, kein automatisches Release aus PRs.
4. Workflow führt Unit-Tests/Lint aus, baut signierte Release-APK, prüft APK-Signatur mit apksigner und erstellt SHA-256-Datei. Bei Fehler keine Veröffentlichung. Erst dann entsteht ein neues GitHub-Prerelease mit APK und Prüfsumme; alpha.1 ist bereits veröffentlicht.
5. Für Updates prototypeVersion und prototypeVersionCode in mobile-app/android/gradle.properties erhöhen; gleicher Schlüssel und App-ID. Keine bestehenden Tags/Releases überschreiben. APK-Signatur identisch; Debug-Variante ist separat installierbar.

Die APK liegt direkt unter https://github.com/mmue90/better-baby-cam/releases (nach Veröffentlichung). Privates Repository bedeutet Zugriff nur für berechtigte GitHub-Nutzer. APK auf dem Smartphone herunterladen und öffnen; Android fragt ggf. nach Erlaubnis zur Installation unbekannter Apps für den Browser/Dateimanager. Diese Erlaubnis nach Installation wieder entziehen. Kein In-App-Updater oder Play-Dienste. Netzwerkberechtigung für das WSS-Labor ab Alpha 2; Obtainium ist optional und unabhängig vom lokalen Betrieb. Prüfsumme auf vertrauenswürdigem Weg kontrollieren, z. B. sha256sum -c oder PowerShell Get-FileHash -Algorithm SHA256. SHA-256 ergänzt, ersetzt aber nicht die APK-Signatur.

CI-Debug-Artefakt ist lediglich Entwicklungsbuild mit wechselndem CI-Debugschlüssel; nicht als reguläres Release verteilen. Kein Release ohne Nutzerfreigabe. Kein Einsatz am Kind vor dokumentierter Validierung.

Falls die Veröffentlichung nach erfolgreicher Tag-Erstellung abbricht, bleibt der Tag bestehen; Fehler prüfen und den Release manuell am verifizierten Commit vervollständigen oder die nächste Version verwenden. Keine Tags überschreiben.

## Obtainium (optional, 06.12.2026)

Quelle: https://github.com/mmue90/better-baby-cam . Privates Repository: in GitHub einen Fine-grained Personal Access Token mit Ablaufdatum, Resource owner mmue90, ausschließlich better-baby-cam und Contents: Read-only (Metadata automatisch read-only) erzeugen. Keine Schreibrechte, keine Secrets-/Actions-Berechtigung. Token nur in Obtainium unter quellenspezifischen GitHub-Einstellungen hinterlegen, nie im Repo, Chat, Export oder Babyfon. Kein GitHub-Proxy mit Token verwenden. Vorabversionen einschließen, Entwürfe ausschließen, Verify latest tag aus; kein Track-only. Optional APK-RegEx (passende Dateien auswählen) `^better-baby-cam-lab-.*\.apk$`. Nur die signierte App-ID io.github.mmue90.betterbabycam.prototype, nicht .debug. Aus Hintergrundupdates ausschließen, Überwachung vor jedem Update stoppen; nach Update ausdrücklich starten, Verbindung und Alarm erneut prüfen. Keine automatische Wiederaufnahme voraussetzen.

Token bei Ablauf erneuern; bei 404/401 zunächst Zugang und Berechtigungen prüfen, keine breiten Classic-Token als Standard. Obtainium-Download eines privaten Assets und Android-Update am Gerät separat testen; bei Downloadproblem manuell authentifiziert über GitHub Releases installieren. Wiki: https://wiki.obtainium.imranr.dev/sources/ und https://docs.github.com/en/rest/releases/assets .

Alpha 2: 0.1.0-alpha.2 / VersionCode 2 im Aufgabenbranch vorbereitet. Bestehende Signier-Secrets/App-ID und manueller Workflow unverändert. Kein neuer Release durch diesen Commit. Nutzer prüft und mergt, startet den Workflow auf main; signierte Labor-APK dann als Testbasis für Abschnitt 5 verwenden. T36: Obtainium-Erkennung, Download, Signatur-/Versionsabgleich, Update von signierter Alpha 1 und lokale Datenpersistenz prüfen. Alpha 1 hatte noch keine Laboridentität; Erhalt der PKI/Serveradressen erst beim nächsten signierten Update ab Alpha 2 real prüfen. Debug-Daten werden nicht übernommen.

## Lizenz- und Quellcodepflichten (10.12.2026)

GPL-3.0-or-later für eigenen App-Code. Projektlizenz und verfügbare Fremdlizenztexte werden als APK-Assets mitgeführt. Vor Weitergabe an Dritte korrespondierenden Quellcode zur exakten APK-Build-Revision einschließlich Build-Skripten und erforderlichen Informationen zugänglich machen; privater GitHub-Zugang nur dann ausreichend, wenn alle Empfänger ihn tatsächlich haben. Vollständige native WebRTC-/AAR-/APK-Lizenzprüfung und Release-Source-Bundle offen. Keine automatische öffentliche Verbreitung. Siehe LICENSING.md.

## Alpha 5 – Identitätsbestand bei Updates

Vor dem Update die Überwachung stoppen und unter Einstellungen → Labor-Zertifikate verwalten prüfen, ob eine gültige Identität gespeichert ist. Originale PKI-Importdateien und Passwort sicher aufbewahren. Alpha 5 (VersionCode 5) verwendet unverändert die Release-App-ID, Signaturkonfiguration und verschlüsselte V1-Speicherdatei. Nach Update ohne Deinstallation im selben Android-Profil müssen Identität/Serveradressen erhalten bleiben; neue Status-/Fehleranzeige in Einstellungen. Bei Fehler nicht vorschnell löschen oder neu importieren; zuerst genaue Meldung notieren. Bereits durch Deinstallation/Datenlöschung verlorene Schlüssel sind nicht wiederherstellbar. Automatisierter Emulator-Update-Test mit temporärem Debug-Schlüssel ist kein neuer Debug-Verteilungsworkflow und verwendet keine Release-Secrets. [Details](ANDROID_LAB_IDENTITY.md). Reales Obtainium-Update erneut prüfen; kein Release durch Aufgabenbranch.

Befund 10.12.2026: Alpha 5 veröffentlicht, vollständige Emulator-Update-Regression erfolgreich. Nutzer bestätigt erhaltene Laboridentität nach Update. Weitere Smartphone-Persistenzprüfungen (Adressen/Einstellungen, Neustarts und WSS-mTLS) offen; kein vollständiger T36-Abschluss. Siehe ANDROID_TESTRESULTS.md.
