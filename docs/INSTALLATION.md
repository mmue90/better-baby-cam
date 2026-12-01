# Grundinstallation Kinderclient (D11/D12)

Laborstand, noch nicht auf dem Pi getestet.

1. Im Raspberry Pi Imager Pi Zero 2 W und Raspberry Pi OS Lite (64 Bit, Trixie) wählen.
2. Hostname babycam-child-01, individuellen administrativen Benutzer, 2,4-GHz-WLAN, Land DE, Europe/Berlin und SSH mit öffentlichem Schlüssel konfigurieren. Raspberry Pi Connect nicht aktivieren.
3. SD schreiben, Pi zunächst ohne USV/IR betreiben, per SSH anmelden.
4. Architektur prüfen: `dpkg --print-architecture` (arm64), `cat /etc/os-release` (trixie).
5. Repository auf dem Entwicklungs-PC auschecken (privat; keine GitHub-Tokens auf den Pi kopieren). Den Ordner child-client per SCP übertragen. Beispiel unter PowerShell, aus dem Repository-Stamm, Benutzername bei Bedarf ersetzen:

```powershell
scp -r child-client babycam@babycam-child-01.local:~/
ssh babycam@babycam-child-01.local
```

6. Auf dem Pi:

```bash
sudo apt update
sudo apt upgrade -y
sudo bash ~/child-client/scripts/install.sh
sudo reboot
```

7. Nach Neustart SSH und `/opt/babycam/venv/bin/babycam-core --version` prüfen; analog media. Skript erneut ausführen (T21).

Das Skript installiert APT-Pakete, eine venv mit Systempaketen, das Python-Paket, eine Standardkonfiguration (nur wenn noch nicht vorhanden) und prüft Imports/GStreamer-Elemente. Keine Änderungen an SSH, WLAN, GPIO, Boot-Overlays oder Watchdog; keine Babyfon-Dienste. APT-Paketnamen und Hardwarekompatibilität müssen auf Trixie/arm64 bestätigt werden. Keine fixierten Paketversionen; daher wiederholbarer Ablauf, keine bitidentischen Images. Keine unbeaufsichtigten Upgrades im laufenden Babyfon.

Nächste Schritte: Kamera/H.264, I²S, I²C einzeln validieren; Dienstkonten, IPC-Lebenszyklus und systemd erst danach aktivieren.
