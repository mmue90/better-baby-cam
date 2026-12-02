# Entwicklungsablauf

GitHub ist nach Freigabe des Initialisierungs-PR die maßgebliche Quelle. Lokale ChatGPT-Projektdateien sind dann Momentaufnahmen.

## Einrichtung unter Linux/WSL

Git und Python 3.11 oder neuer installieren (unter Ubuntu zusätzlich python3-venv). Repository klonen, in VS Code öffnen, virtuelle Umgebung gemäß README erstellen und den Interpreter aus .venv auswählen. Codex liest AGENTS.md. Python-Version und Systempakete auf dem Raspberry Pi sind noch zu verifizieren (O03).

## Arbeitsweise

1. Aufgabe mit Anforderungs-ID und Abnahmekriterien festlegen.
2. Von aktuellem main einen feature/, fix/, docs/ oder chore/-Branch erstellen.
3. Kleine Änderungen und Tests erstellen, lokal prüfen und committen.
4. Branch pushen, Pull Request öffnen, CI und Review prüfen.
5. Hardwaretests getrennt auf Laborgeräten ausführen; Resultate mit Commit-SHA dokumentieren.
6. Merge erst nach Nutzerfreigabe; keine automatische Auslieferung.

## Status

Python 3.11 als vorläufige Mindestversion; CI für 3.11 und 3.13. Keine Hardwarebibliotheken als pip-Abhängigkeiten, solange Ziel-OS und Paketverfügbarkeit ungeprüft sind. Keine systemd-Units aktivieren, bevor Dienstlebenszyklus und Watchdog tatsächlich implementiert sind. Abhängigkeiten und Actions-Versionen vor einem Release auf reproduzierbare, geprüfte Stände fixieren. O13 bleibt bis zur Einrichtung von Installationsskript und systemd offen.

## Kinderclient auf Raspberry Pi

D11/D12: Raspberry Pi OS Lite (64 Bit, Trixie) im Imager auswählen, SSH mit öffentlichem Schlüssel und 2,4-GHz-WLAN konfigurieren. Siehe [INSTALLATION.md](INSTALLATION.md). Das Skript installiert nur die Entwicklungsbasis und keine laufenden Babyfon-Dienste. Keine automatische Änderung von GPIO, SSH, WLAN oder Boot-Konfiguration.
