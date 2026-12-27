# Android Alpha 2 – Laboridentität und TLS

Stand 03.12.2026 | Abschnitt 2 | Implementierung im Aufgabenbranch, D19 weiterhin Laborentwurf. Kein produktives Pairing und noch kein WSS-Netzwerkbetrieb.

## Automatischer Android-Export ab 27.12.2026

Mit dem aktualisierten Ordner `child-client` erzeugt `lab.pki` für jeden Client direkt die Android-Datei `client.p12`. Der Simulator verwendet denselben Export. Voraussetzung sind Linux und das OpenSSL-3-Kommando aus dem Paket `openssl`. Der Pi-Installer installiert es mit. Die vorhandene Android-App bleibt unverändert.

Nur bei einer neuen Laboridentität auf dem Pi ausführen. Für eine bereits funktionierende Kopplung ist kein Schritt erforderlich.

```bash
cd ~/child-client
openssl version
PI_IP=$(ip -4 -o addr show wlan0 | awk 'NR==1 {split($4,a,"/"); print a[1]}')
PYTHONPATH="$PWD/scripts/a3b_support:$PWD/src" \
  /opt/babycam/venv/bin/python -m lab.pki --out "$HOME/babycam-a3b" \
  --bind "$PI_IP" --port 8443 --servers 1 --clients 1 --no-mdns
```

Das Ziel muss neu sein. Bei der Abfrage getrennte starke Passwörter für CA und Client verwenden. Für den Client gelten mindestens zwölf Zeichen und höchstens 256 UTF-8-Bytes ohne NUL oder Zeilenumbruch. Den privaten Schlüssel und das Passwort übergibt das Werkzeug über getrennte Pipes an OpenSSL. Vor dem Anlegen des Zielverzeichnisses liest es die verschlüsselten Container zurück und vergleicht Schlüssel, Zertifikat und CA. Bei einem Exportfehler gibt es keinen automatischen Rückfall auf das ältere Format.

Im Android-Laborimport die drei Dateien aus `~/babycam-a3b/client-1/` auswählen und das Client-Passwort verwenden. Den CA-Fingerprint separat vergleichen. Beim Gerätetest den direkten Import ohne manuelles Repacking und die Anmeldung an Server 1 prüfen. Hardwaretest offen.

Für bereits erzeugte, abgewiesene Altdateien bleibt der bisherige Reparaturweg erhalten. Er schreibt ausschließlich eine neue Datei. Für den Import diese Datei zusammen mit der bisherigen ca.pem und peers.json aus demselben Verzeichnis verwenden.

```bash
cd ~/child-client
/opt/babycam/venv/bin/python scripts/repack_lab_identity.py \
  "$HOME/babycam-a3b/client-1" --out "$HOME/babycam-a3b/client-1/client-android.p12"
```

Der API-35-Test verlangt jetzt den erfolgreichen Direktimport der mit cryptography 43.0.0 erzeugten Identität und vergleicht sie mit dem erneut verpackten Container. Ältere Befunde unten dokumentieren das frühere Verhalten.

## Import vorbereiten

Der vorhandene Simulator erzeugt mit `python -m lab.pki` die Labor-PKI (siehe [simulator/README](../simulator/README.md)). Aus genau einem Client-Verzeichnis (z. B. client-1) werden lokal und vertrauenswürdig übertragen:

| Datei | Inhalt |
|---|---|
| client.p12 | Individueller passwortgeschützter Client-Schlüssel, Leaf und ggf. CA |
| ca.pem | Öffentliches Labor-CA-Zertifikat |
| peers.json | client_id, client_spki_sha256, ca_sha256, servers mit server_id, dns_name, port, spki_sha256 |

Nicht den APK-Signierschlüssel, server.key, offline-ca/ca.key oder Dateien anderer Client-Identitäten verwenden. Kein Schlüsselmaterial in Git, Chat oder Release-Assets. Dokumentauswahl lokal durchführen, keine Cloud-Speicher nötig. Der Import unterstützt das aktuell vom Simulator erzeugte Format: eine selbstsignierte P-256-Labor-CA (pathLen 0, keyCertSign), ein direkt signiertes Client-Leaf (SHA-256/ECDSA, clientAuth, digitalSignature, exakte URI-SAN) und bis zu vier unabhängige Server-Pins. Keine Zwischen-CA oder beliebigen weiteren PKCS12-Schlüssel. Diese Einschränkung entspricht dem aktuellen Generator; kein allgemeiner Zertifikatsmanager.

## Bedienung

1. App öffnen → Labor-Zertifikate verwalten. Die interne Simulation bleibt verfügbar, auch ohne importierte Identität.
2. Die drei Dateien über Androids System-Dateiauswahl auswählen, PKCS12-Passwort eingeben, **Dateien prüfen und Fingerprints anzeigen**.
3. Die angezeigten CA-, Client- und sämtlichen Server-Fingerprints sowie IDs unabhängig am vertrauenswürdigen PKI-Rechner kontrollieren, nicht nur gegen dieselben übertragenen Dateien. Beispiel zur unabhängigen Kontrolle auf dem PKI-Rechner (öffentliche Fingerprints; kein Schlüssel-Export):
   ```sh
   openssl x509 -in client-1/ca.pem -noout -fingerprint -sha256
   openssl x509 -in server-1/server.pem -pubkey -noout | openssl pkey -pubin -outform DER | openssl dgst -sha256
   ```
   Der CA-Fingerprint bezieht sich auf das DER-Zertifikat, die Client-/Server-Pins auf DER-SPKI. Client-Pin und IDs aus dem vertrauenswürdigen ursprünglichen peers.json prüfen. Bei Abweichung abbrechen, niemals bestätigen.
4. **Geprüft – speichern**. Bei Neustart wird der lokale Bestand erneut geprüft und angezeigt. Die Anzeige bedeutet nur lokal validierte Provisionierung, **keinen erfolgreichen Netzwerk-Handshake**. Transferkopien auf dem Smartphone anschließend entfernen.
5. Fehlerhafte Eingaben werden abgelehnt; vor bestätigtem Import wird der vorhandene Bestand nicht ersetzt. Löschen entfernt lokalen AES-Schlüssel und Datei. Serverseitige Zulassung separat widerrufen (Simulator-README). Zertifikatswechsel erfordert ausdrücklich neuen geprüften Import. Ein abgelaufenes Zertifikat ist nicht mehr nutzbar; kein stiller Downgrade.

## Implementierung

- PeerManifestCodec: striktes, begrenztes JSON (64 KiB je Importdatei), keine unbekannten/doppelten Felder, UUID v4, exakter DNS-Name, Ports 1024–65535, eindeutige IDs/Pins; kein Vertrauen in mDNS. Ein Manifest ist selbst nicht signiert, deshalb expliziter unabhängiger Fingerprint-Abgleich.
- CertificateImporter/CertificateRules: X.509, PKCS12, PKIX-Pfad zum einzigen Labor-Trust-Anchor, Gültigkeit, Rollen/EKU, KU, Kurve und Signaturalgorithmus, exakte SAN-Bindung, CA-/Client-SPKI-Fingerprint und Schlüsselbesitz via signierter Zufallschallenge. Expliziter Allowlist-Widerruf statt Online-CRL/OCSP im isolierten Labornetz.
- IdentityStore/IdentityEnvelope: private PKCS8-Schlüsselbytes und Zertifikate/Manifest in einem versionierten AES-256-GCM-Container mit providererzeugter 96-Bit-IV und AAD; AndroidKeyStore-AES-Schlüssel nicht exportierbar, app-private noBackupFilesDir, AtomicFile, erneute Prüfung nach Schreiben und beim Laden. Kein persistiertes PKCS12-Passwort, keine Klartext-Schlüsseldatei, keine System-CA, kein Backup. Arbeitskopien nach Möglichkeit überschreiben. JVM/Provider können Kopien behalten; der importierte Leaf-Schlüssel liegt für TLS im Prozessspeicher, nicht als hardwaregebundener EC-Schlüssel. Kein Nachweis hardwaregestützter AES-Ablage auf jedem Gerät. Keine Biometrie pro Handshake, damit später Hintergrundbetrieb möglich ist; bei Keystore-Fehler blockieren.
- TlsContextFactory/LabTlsContext: pro Versuch eigener TLS-Kontext mit genau einer Labor-CA, Client-KeyManager und zusätzlicher SPKI-/SAN-/EKU-Prüfung während Zertifikatsprüfung. Nur TLS 1.3, HTTPS-Endpoint-Identification auf dem Socket, erneute Prüfung des Peer-Zertifikats und des tatsächlich gesendeten Client-Zertifikats nach Handshake. Keine ungeprüfte SocketFactory für WSS exportiert. authenticate() erwartet bereits verbundenen, vom späteren WLAN-Adapter ausgewählten Socket, prüft vor Anwendungsdaten und schließt bei Fehler. Keine 0-RTT-API oder Daten vor Handshake. Der spätere WSS-Adapter muss vor Upgrade diesen Sicherheitsvertrag einhalten, keine TLS-Session zwischen Versuchen wiederverwenden, die Gesamtfrist per Socketabbruch erzwingen, I/O-Timeouts setzen, Netzwerkbindung/Hostnameprüfung und Widerruf laufender Verbindungen sicherstellen. Derzeit gibt es keine Netzwerkberechtigung und keinen aufrufenden WSS-Adapter.
- IdentityActivity: nicht exportiert, lokale Dateiauswahl ohne dauerhafte URI-Freigaben, Passwortfeld ohne State/Autofill, FLAG_SECURE, Import/Keystore auf Worker-Thread. Kein Zertifikatimport in den System-TrustStore. Kein automatischer Import oder Verbindungsstart.

## Tests und Grenzen

12 neue JVM-Testmethoden mit zur Laufzeit per JDK-keytool erzeugter temporärer Labor-PKI: gültiger Import, falsches Passwort/Rolle/CA-Fingerprint/Client-Pin, striktes Manifest, AES-GCM-Roundtrip und Manipulation, Server-Pin/Rolle/SAN, falsche Client-ID, echte TLS-1.3-mTLS-Handshakes auf Loopback, Ablehnung von TLS 1.2, fehlender Client-Authentifizierung und falschem Server-Pin. Keine echten Schlüssel im Testrepository. Fixture-Dateien werden nach Tests gelöscht. Testberichte sind keine Android-Keystore- oder Conscrypt-Abnahme.

Manuell auf Pixel 9a/GrapheneOS: tatsächliche Python-generierte PKCS12-Datei importieren, falsches Passwort/vertauchte Dateien/abgelaufene Zertifikate ablehnen, Bestätigung abbrechen, gespeicherte Identität nach App-/Telefonneustart laden, Löschung und Neuimport prüfen, App-Simulation erneut testen. Danach Abschnitt 3: tatsächlicher Android-mTLS/WSS-Interop, WLAN-Bindung und Ausfalltests. T39/T44 bleiben offen bis Geräte-/Interop-Nachweis. Keine App-Versionserhöhung, kein Release in Abschnitt 2.

Abschnitt 3 bindet die Laboridentität an den WSS-Modus. Import/Löschung nur bei gestopptem Testdienst; [Bedienung des WSS-Labors](ANDROID_NETWORK.md). Reale Android-Keystore-/TLS-Interop bleibt zu prüfen.

## Update-Persistenz und Diagnose (10.12.2026)

Nutzer meldet Verlust der importierten Identität nach App-Update. Exakte Ausgangs-/Zielversion, Updateart, Profil, vorheriger Speicherzustand und Fehlermeldung nicht nachgewiesen. Vergleich der Tags Alpha 2 bis Alpha 4: IdentityStore/IdentityEnvelope, Application-ID, Keystore-Alias und Speicherformat unverändert. Kein bestätigter Löschpfad bei regulärem Update. Der seit Alpha 3 vorhandene Einrichtungsdialog prüfte den bestehenden Identitätsbestand nicht; dies ist ein bestätigter UI-Mangel, aber nicht als Ursache eines tatsächlichen Datenverlusts belegt.

Alpha 5 behält die bisherige verschlüsselte Datei `noBackupFilesDir/lab-identity.v1`, den Keystore-Alias `babycam.lab.identity.aes.v1`, AES-GCM-Version/AAD und Manifestprüfung bei. Kein Umschreiben/Neuerzeugen bei Versionswechsel, kein unverschlüsseltes Backup. Beim Start/Zurückkehren wird die Identität auf Worker geprüft und in Einstellungen angezeigt; gültiger Altbestand unterdrückt den Ersteinrichtungsdialog. Neu: lokale nicht geheime boolesche Diagnosemarkierung nach erfolgreichem Lesen/Speichern. Fehlende Datei bei erkennbarem Altbestand, unvollständiger AtomicFile-Schreibvorgang, fehlender/unbrauchbarer Schlüssel, Ablauf/Zeitfehler, Integritäts-/Lesefehler und Validierungsfehler werden unterschieden. Alte .bak-Datei weiterhin über AtomicFile lesen; .new allein nicht als bestätigt übernehmen. Keine automatische Löschung, keine automatische Schlüsselrotation oder Vertrauenslockerung. Bei Fehler keine TLS-/Medienfreigabe. Marker ist kein Vertrauensnachweis und bei vollständigem Datenverlust nicht verfügbar.

Bei regulärem Update mit gleicher App-ID und Signatur im selben Android-Benutzerprofil soll der Bestand einschließlich Serveradressen erhalten bleiben. Deinstallation, Datenlöschung, anderes Profil oder Debug-/Release-Wechsel können ihn nicht erhalten. Android-Backup bleibt deaktiviert; noBackupFilesDir ist persistenter app-interner Speicher, kein Cache. Ohne vorhandene verschlüsselte Datei und passenden AES-Schlüssel ist der Altbestand nicht wiederherstellbar. Originale client.p12/ca.pem/peers.json und Passwort sicher separat aufbewahren. Nicht vor Diagnose löschen oder neu importieren.

Automatisierter T36/T39/T44-Update-Test: Workflow android-identity-update.yml baut den veröffentlichten Alpha-4-Quellstand und den aktuellen Stand mit demselben kurzlebigen Debug-Schlüssel, installiert im API-35-Emulator, importiert eine frisch erzeugte Test-PKI über den alten IdentityStore, speichert Serveradresse/UI-Option, aktualisiert per adb install -r, prüft identische Ciphertext-Datei, Client/CA/Manifest, Schlüsselbesitz, Adressen und UI-Option nach erneutem Prozessstart. Zusätzlich simulierte fehlende Datei und manipulierte GCM-Datei ohne automatische Löschung, Wiederherstellung und ausdrückliche Löschung. Test-APK nur CI, keine produktiven Secrets/Artefakte. Kein Ersatz für Obtainium-/GrapheneOS-Test. [Release-Anleitung](ANDROID_RELEASE.md).

Geräte-/CI-Befund 10.12.2026: Emulator-Update-Regression vollständig bestanden (PR #45, Lauf 48531913325, alle vier Instrumentierungsphasen erfolgreich). Alpha 5 veröffentlicht; Nutzer bestätigt Erhalt der gespeicherten Laboridentität nach Update. T36-Identitätsteil bestanden; T39/T44 nur Teilnachweis. Separater Nachweis der Adressen/Einstellungen, WSS-mTLS und Neustarts auf dem Smartphone sowie Ursache des früheren Verlusts offen. [Testergebnisse](ANDROID_TESTRESULTS.md).

10.12.2026: Nutzer meldet Importablehnung beim Prüfen der auf dem Pi erzeugten PKI vor Fingerprintdialog; Pi-Zeit synchron, CA gültig, OpenSSL PKCS12-MAC/Entschlüsselung erfolgreich, Python 3.13.5 / cryptography 43.0.0 / OpenSSL 3.5.9, PBES2 AES-256-CBC/PBKDF2 HMAC-SHA256, 20000 Iterationen, MAC SHA256. Kein Nachweis der Ursache; bisherige Simulatorversion cryptography 46.0.4. Alpha 6 vorbereitet: redigierte Importstufen (Dateilesen, CA/Manifest, Container, Schlüssel, Kette, CA-/Client-Pin, CA-/Leaf-Validierung, Schlüsselbesitz) statt Sammelfehler, keine Rohfehler oder Geheimnisse, FLAG_SECURE bleibt. Bestehende Validierung/verschlüsselte Speicherung unverändert, keine automatische Löschung, keine Lockerung von TLS oder Fingerprints. Bei Importfehler Stufencode abschreiben; alter Bestand erhalten. JVM-Negativtests und bisherige Update-/Interop-Regression; Pi-PKI auf Gerät erneut prüfen. Kein Release in diesem Branch.

Ergänzung: bestehender Android-API-35-Emulator-Update-Workflow prüft zusätzlich eine unabhängige Wegwerf-PKI, erzeugt mit cryptography 43.0.0. Import nur im Speicher, danach unveränderter Altbestand prüfen; bei Fehler fester Stufencode, kein Rohfehler. Keine Gleichsetzung mit Pi-System-OpenSSL oder realem GrapheneOS. Ergebnis offen.

10.12.2026: Beide API-35-Emulatorläufe 48622585003/48622600715 reproduzieren import43_failed / KEY_ENTRY nach erfolgreichem seed und verify (zweimal). Android-/Python-CI erfolgreich. Original 43.0.0-Container geöffnet, aber kein eindeutiger vom Provider als Schlüssel erkannter Alias. Konkrete Bag-Attribut-Ursache nicht bestätigt; bekannte ältere PKCS12-Serialisierungsberichte pyca/cryptography#11453 und #11927. Neu: child-client/scripts/repack_lab_identity.py verpackt bestehende Identität lokal über OpenSSL 3 (AES-256-CBC/PBKDF2, SHA256-MAC, 20000 Iterationen), Passwort interaktiv, keine Klartext-Schlüsseldatei, neue exklusive 0600-Datei, Vergleich Schlüssel/Zertifikate/CA/Manifest-Pins. Originaldateien und Server-Zulassungen bleiben unverändert. CI prüft ursprüngliches 43-Bundle weiterhin (nur KEY_ENTRY als bekannter Fehler akzeptiert, andere Fehler scheitern; bei erfolgreichem Import Identität vergleichen) und verlangt ausnahmslos gültigen Import des neu verpackten Bundles sowie unveränderte Altidentität und weitere fault-Phase. Keine Lockerung der App-Validierung. Gerätetest und neue CI offen. Zukünftige PKI-Erzeugung separat auf kompatiblen Exportpfad umstellen, falls bestätigt.
