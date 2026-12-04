# Temporäres Testlabor unter Windows 11 / Debian WSL 2

Native Docker Engine in Debian, kein Docker Desktop. Standardmäßig zwei
Alpha-2-Simulatoren (TCP 8443/8444). Kein automatischer Containerstart.
Keine Änderung an TLS, Wire-Vertrag oder Android-App.

## Einmalige Vorbereitung

1. Windows 11 ab 22H2 und aktuelles WSL verwenden. In PowerShell:
   `wsl --update` und `wsl --list --verbose`. Debian muss VERSION 2 haben.
2. In der vorhandenen Datei `%USERPROFILE%\.wslconfig` den Abschnitt ergänzen
   (andere Einstellungen erhalten):
   
   ```ini
   [wsl2]
   networkingMode=mirrored
   firewall=true
   ```
   
   Laufende WSL-Arbeiten vorher sichern; `wsl --shutdown` einmalig zum Übernehmen.
   Danach in Debian `wslinfo --networking-mode` prüfen: mirrored.
3. In `/etc/wsl.conf` bei Bedarf systemd aktivieren (bestehende Einstellungen
   nicht überschreiben):
   
   ```ini
   [boot]
   systemd=true
   ```
   
   Danach die Distribution neu starten. Docker Engine und Compose-v2-Plugin
   nach https://docs.docker.com/engine/install/debian/ installieren. Zusätzlich
   python3, python3-venv, iproute2, util-linux und git installieren.
   Normaler WSL-Benutzer braucht Zugriff auf den lokalen Docker-Socket.
   Die docker-Gruppe ist root-äquivalent; nur vertrauenswürdige Benutzer
   aufnehmen, siehe https://docs.docker.com/engine/install/linux-postinstall/.
4. Repository innerhalb des Linux-Dateisystems klonen (z. B. ~/better-baby-cam).
   Bei abweichendem Pfad den Parameter -Repository verwenden. Keine Schlüssel
   unter /mnt/c, in Git oder Cloud-Sync-Verzeichnissen speichern.
5. Die IPv4-Adresse der tatsächlich verwendeten Windows-LAN-Schnittstelle
   (z. B. ipconfig) muss in Debian in `ip -4 address` sichtbar sein.
   Keine VPN-, NAT- oder Docker-Bridge-Adresse verwenden.
   Windows-/Hyper-V- und Linux-Firewall nur für das vorgesehene lokale Testnetz
   konfigurieren: TCP 8443/8444 und UDP 5353 (mDNS); bei weiteren Kameras
   die entsprechenden TCP-Ports. Keine WAN-Freigabe, keine globale Allow-Regel,
   Firewall nicht deaktivieren. Siehe
   https://learn.microsoft.com/windows/wsl/networking und
   https://learn.microsoft.com/windows/security/operating-system-security/network-security/windows-firewall/hyper-v-firewall.
   UDP-Multicast im tatsächlichen WLAN testen; WSL kann je nach Windows-Version
   oder Netzwerkrichtlinie Einschränkungen haben.
   Die konkrete, im Android-Labortest erfolgreich verwendete TCP-Freigabe
   einschließlich PowerShell-Befehlen zur Einrichtung, Kontrolle und Entfernung
   steht in [Hyper-V-Firewall für WSL](../README.md#hyper-v-firewall-für-wsl-temporäre-freigabe).

## Start von Windows

PowerShell-Skripte aus diesem Verzeichnis verwenden. Das Repository muss bereits
in der angegebenen WSL-Distribution liegen. Die Skripte erwarten standardmäßig
Debian, das Repository ~/better-baby-cam und PKI ~/babycam-lab. Alternativ
-Distribution, -Repository und beim Start -LabRoot angeben; Linux-Pfade verwenden.
Aus Windows kann das Repository über `\\wsl.localhost\Debian\home\<Benutzer>\better-baby-cam`
erreicht werden. Keine ExecutionPolicy global abschwächen; lokale Skriptfreigabe
nach geltender Richtlinie.

Erststart (Beispiel-IP ersetzen):

```powershell
.\Start-Testserver.ps1 -Initialize -LanAddress 192.168.1.50
```

Nur bei -Initialize werden Python-Abhängigkeiten für das vorhandene PKI-Werkzeug
installiert und neue Zertifikate erzeugt. Passwörter werden verdeckt abgefragt.
Existiert das PKI-Verzeichnis schon, wird die Initialisierung verweigert.
Offline-CA verschlüsselt separat sichern und vom Laufzeitrechner entfernen,
sobald die sichere Kopie geprüft wurde; nie in einen Container mounten.
Android-Import: nur client-1/client.p12, ca.pem und peers.json über
vertrauenswürdigen lokalen Weg übertragen; keine Geheimnisse in Git oder Logs.
Fingerprints und Pins unabhängig prüfen, Transferkopien danach löschen.
Siehe auch ../README.md und ../../docs/NETWORK_SECURITY_ALPHA2.md.

Weitere Starts:

```powershell
.\Start-Testserver.ps1
.\Start-Testserver.ps1 -Build
.\Start-Testserver.ps1 -Servers 1
```

-Build baut Images nach Codeänderungen neu. Ohne diesen Schalter werden vorhandene
Images wiederverwendet; nur fehlende Images werden gebaut. Beim ersten Setup/Build
kann Internet erforderlich sein; späterer Start benötigt keine Image-Pulls.
-Servers wählt 1–4 bereits provisionierte Server; für mehr als zwei bei der
Erstinitialisierung entsprechend mehr angeben. Bereits laufende höher nummerierte
Simulatoren werden durch einen erneuten Start mit kleinerer Anzahl nicht gestoppt.
Die Compose-Projektnamen babycam-wsl-1 bis babycam-wsl-4 sind für dieses Labor reserviert.

Bei geänderter LAN-IP erst alle Simulatoren stoppen. In den jeweiligen
server-N/config.json nur bind_address auf die neue, in WSL sichtbare IPv4-Adresse
ändern; UUID, Port, Zertifikate und Pins unverändert lassen. Anschließend erneut
starten. Kein automatischer Zertifikatswechsel. Abgelaufene Zertifikate müssen
ordnungsgemäß neu provisioniert werden.

## Stopp von Windows

```powershell
.\Stop-Testserver.ps1
```

Stoppt nur laufende Compose-Simulatorcontainer mit den reservierten Projektnamen
(1–4). Keine Löschung, kein Prune, kein Stoppen des Docker-Daemons, kein
wsl --shutdown. Container, Images und PKI bleiben für den nächsten Test erhalten.
Die manuell angelegte Firewallregel bleibt bestehen und muss nach Testende
[separat entfernt werden](../README.md#hyper-v-firewall-für-wsl-temporäre-freigabe).
Docker Engine oder WSL bei Nichtbedarf separat beenden, nachdem andere laufende
Arbeiten geprüft wurden. Native Docker Engine auf Debian startet üblicherweise
beim Start der Distribution automatisch; falls ausschließlich für das Labor
installiert, kann der Benutzer den Autostart von docker.service/docker.socket
bewusst deaktivieren. Der Launcher ändert keine Dienste dauerhaft.

## Prüfung und Fehlersteuerung

Der Launcher prüft Mirrored Networking, lokale LAN-IP, getrennte Server-IDs/Ports,
restriktive Schlüsselrechte und die lokale Docker Engine. Er prüft nach dem
Start den Steuersocket und den TCP-Listener, nicht die tatsächliche mTLS-Verbindung
von Android oder die Erreichbarkeit von mDNS im WLAN. Bei Teilstartfehler
Stop-Testserver.ps1 ausführen. Für lokale CLI (in Debian):

```bash
docker ps --filter label=com.docker.compose.project=babycam-wsl-1
docker exec -it babycam-wsl-1-simulator-1 python -m lab.ctl show
docker exec -it babycam-wsl-1-simulator-1 python -m lab.ctl no-ack
docker exec -it babycam-wsl-1-simulator-1 python -m lab.ctl normal
```

Der tatsächliche Containername steht in docker ps. Weitere Kommandos siehe
../README.md. Fehlersimulationen sind flüchtig, Schlüssel bleiben bestehen.
Keine Produktfreigabe; WSL-/Windows-/WLAN-/Android-Tests noch offen.
