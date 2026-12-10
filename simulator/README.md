# Externer Kinderclient-Simulator – Alpha 2

Erster Implementierungsentwurf für [babycam.lab v1](../docs/NETWORK_SECURITY_ALPHA2.md), **nur Labor**. Kein echtes Audio/Video, kein Signaling/TURN, keine Produktidentitäten. Ein Prozess und eine Elternsitzung je Kamera. Keine Datenbank oder Webverwaltung.

## Windows 11 / WSL 2

Für den temporären Testbetrieb: [Windows-/WSL-Start- und Stoppanleitung](windows/README.md). Native Docker Engine in Debian, Mirrored Networking, standardmäßig zwei Simulatoren. Keine Änderung der Labor-PKI oder des Wire-Vertrags.

### Hyper-V-Firewall für WSL (temporäre Freigabe)

Bei Mirrored Networking kann die Hyper-V-Firewall eingehende WSS-Verbindungen
blockieren, obwohl die Simulatorcontainer gesund sind und ihre TCP-Listener
laufen. Die folgende gezielte Freigabe hat laut manuellem Test vom 03.12.2026
den Android-Verbindungsaufbau ermöglicht. Die Launcher ändern keine Firewallregeln.

In **Windows PowerShell als Administrator** zunächst die aktive Richtlinie
und die vorhandenen WSL-Regeln prüfen:

```powershell
$wslId = '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}'
Get-NetFirewallHyperVVMSetting -PolicyStore ActiveStore -Name $wslId
Get-NetFirewallHyperVRule -VMCreatorId $wslId |
    Format-Table Name, Direction, Action, Protocol, LocalPorts
```

Die folgenden Beispieladressen durch die tatsächliche, in WSL sichtbare
LAN-IPv4-Adresse (bind_address in server-N/config.json) und das vorgesehene
lokale Testsubnetz mit korrektem CIDR-Präfix ersetzen. Bei zwei Simulatoren
nur TCP 8443 und 8444 freigeben; bei anderer Anzahl die Liste auf die tatsächlich
benutzten Ports anpassen (z. B. 8443–8446 bei vier Instanzen).

```powershell
$lanAddress = "192.168.1.50"
$testSubnet = "192.168.1.0/24"

New-NetFirewallHyperVRule `
    -Name "BetterBabyCam-WSS" `
    -DisplayName "Better Baby Cam - WSS" `
    -Direction Inbound `
    -VMCreatorId $wslId `
    -Protocol TCP `
    -LocalAddresses $lanAddress `
    -LocalPorts 8443,8444 `
    -RemoteAddresses $testSubnet `
    -Action Allow
```

Bei einer bereits vorhandenen gleichnamigen Regel deren Einstellungen prüfen;
bei geänderter LAN-IP oder geändertem Subnetz die eigene Regel entfernen und
mit den neuen Werten erstellen. Keine globale Inbound-Allow-Regel, keine
Firewallabschaltung und keine WAN-Freigabe. Weitere Windows-/Linux-Firewall-
oder WLAN-Richtlinien können den Zugriff ebenfalls einschränken.
Vorhandene WSL-mDNS-Freigaben (UDP 5353) nicht duplizieren; zusätzliche
Multicastfreigaben nur bei Bedarf und auf das Testnetz begrenzt einrichten.
Manuelle WSS-IP-Eingabe benötigt kein mDNS.

Danach Android-WSS-Labortest mit der tatsächlichen LAN-IP starten. Ein
Neustart der Simulatoren ist dafür normalerweise nicht nötig. Bei Problemen
in Debian `sudo ss -ltnp` und optional
`sudo tcpdump -ni any 'tcp port 8443 or tcp port 8444'` prüfen.
Ein lokaler TCP-Listener allein beweist weder WLAN-Erreichbarkeit noch mTLS.

Nach Beendigung der Tests zuerst die Android-Überwachung und die Simulatoren
stoppen. Anschließend die selbst angelegte Firewallregel in einer administrativen
Windows PowerShell entfernen:

```powershell
Remove-NetFirewallHyperVRule -Name "BetterBabyCam-WSS"
```

Kontrolle (keine Ausgabe, wenn die Regel nicht mehr vorhanden ist):

```powershell
Get-NetFirewallHyperVRule -Name "BetterBabyCam-WSS" -ErrorAction SilentlyContinue
```

Die Regel bleibt sonst auch nach dem Stoppen der Simulatoren bestehen.
Andere Firewallregeln, insbesondere systemseitige WSL-Regeln, nicht löschen.
Beim nächsten Test die benötigte Freigabe erneut anlegen.

Microsoft-Referenzen: [WSL-Netzwerk](https://learn.microsoft.com/windows/wsl/networking)
und [Hyper-V-Firewall](https://learn.microsoft.com/windows/security/operating-system-security/network-security/windows-firewall/hyper-v-firewall).

## Installation (Linux-Docker-Host)

Docker Engine mit Compose v2 und Python 3.11+ auf dem vertrauenswürdigen PKI-Rechner. Aus dem Repository:

```sh
cd simulator
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m lab.pki --out "$HOME/babycam-lab" --bind 192.168.1.50 --servers 2
```

Die Beispiel-IP durch die tatsächliche private LAN-Adresse des Docker-Hosts ersetzen. Das Ausgabeverzeichnis muss neu sein und außerhalb des Git-Arbeitsverzeichnisses liegen. Passwörter werden verdeckt abgefragt. Für jede Kamera entstehen eigene Schlüssel/UUIDs und Ports ab 8443, für jede App ein passwortgeschütztes PKCS12. CA 365 Tage, Leaf 90 Tage. Offline-CA separat sichern; nur das jeweilige Serververzeichnis auf den Host übertragen. Keine Schlüssel in Git oder Chat. Client erhält lokal vertrauenswürdig client.p12, ca.pem und peers.json; CA-Fingerprint und SPKI-Pins unabhängig vergleichen. peers.json ist eine lokale Provisionierungshilfe, kein vereinbartes Android-Importformat. Transferkopien sicher löschen. Bei Schlüsselwechsel neu provisionieren.

```sh
export LAB_UID=$(id -u) LAB_GID=$(id -g)
export LAB_SERVER_DIR="$HOME/babycam-lab/server-1"
docker compose -p babycam1 up -d --build
docker compose -p babycam1 logs -f
```

Nicht als root starten; UID/GID müssen die privaten Dateien lesen können. Zweite Instanz mit LAB_SERVER_DIR=.../server-2 und Projektname babycam2 starten. Hostnetzmodus ermöglicht mDNS ohne Portweiterleitung; nur die konfigurierte IPv4-Adresse wird für WSS gebunden. Firewall auf TCP 8443/8444 und mDNS UDP 5353 im vorgesehenen Testnetz beschränken, keine WAN-Freigabe. Docker Desktop/NAS-Netzwerk und IPv6 noch nicht validiert. Optional mdns=false in config.json für manuelle Discovery. Container ist read-only, ohne zusätzliche Fähigkeiten, mit 128-MiB-Limit (nicht gemessen).

## Bedienung

```sh
docker compose -p babycam1 exec simulator python -m lab.ctl show
docker compose -p babycam1 exec simulator python -m lab.ctl sensor camera fail
docker compose -p babycam1 exec simulator python -m lab.ctl no-ack
docker compose -p babycam1 exec simulator python -m lab.ctl after 1800 disconnect
docker compose -p babycam1 exec simulator python -m lab.ctl normal
```

Weitere Befehle: mute (keine HB/ACK/Status), disconnect (Sitzung schließen und Wiederverbindung verweigern), cancel (geplante Störung löschen), sensor microphone|motion_detector|sound_detector ok|fail, age camera|audio Zahl|unknown, battery 0..100|unknown, power battery|external|charging|unknown, event motion|sound on|off. Verzögerung after 15..86400 Sekunden. normal setzt Transport und Sensoren zurück, nicht Akku/Ereignisse oder geplante Störungen. revoke CLIENT_UUID entfernt Zulassung sofort im laufenden Prozess; für dauerhaften Widerruf auch config.json anpassen und Container neu starten. Neustart per docker compose restart simulator erzeugt neue boot_id. Kein Netzwerk-Adminport.

## Prüfung und Grenzen

```sh
python -m unittest discover -s tests -v
```

Unit- und TCP/TLS/WSS-Integrationstests sind Teilnachweise T39/T41/T42/T44, keine Abnahme. Die Integrationstests starten den echten Simulator auf Loopback mit frisch erzeugter temporärer PKI; kein GitHub-Secret und kein Schlüsselartefakt. CI führt zusätzlich einen mTLS-/Hello-/Status-/HB-/ACK-Test gegen das gebaute Docker-Image aus. Testergebnis siehe GitHub Actions zum jeweiligen Commit. Offen bleiben Android-Interop, mDNS im echten WLAN, Ressourcenmessung, Android-Zertifikatsimport und reale Alarmzeiten. Loopback ist nur für diese Tests mit mdns=false vorgesehen. Vier angenommene TCP-Sockets insgesamt (einschließlich aktiver Sitzung), mit TLS-/Upgrade-Fristen. Die Eindeutigkeit von request_id über eine beliebig lange Sitzung liegt beim Sender; der Simulator spiegelt die ID ohne unbegrenzte Historie. Diese Empfängerprüfgrenze ist im Review zu bewerten. Kein Einsatz am Kind.

## Separater A3b-WebRTC-Sender

Der einmalige synthetische D10a-Sender `lab.webrtc_sender` ist kein Bestandteil des normalen Docker-WSS-Dienstes. Er benötigt den Kinderclient-Checkout (PYTHONPATH) und native GI/GStreamer-Pakete sowie vorhandene cryptography-PKI-Bausteine. Nur isoliertes Testnetz, kein Kamera-/Mikrofonzugriff, kein Auto-Start. [A3b-Aufbau und Android-Test](../docs/ANDROID_A3B_MEDIA_LAB.md).
