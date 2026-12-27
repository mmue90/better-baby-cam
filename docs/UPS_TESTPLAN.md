# USV im Kinderclient – Installation und Prüfung

Stand 27.12.2026 · Laborprofil UPS-1 · Zielhardware offen

Ziel ist die Anzeige eines geschätzten Akkustands pro Kinderclient während einer authentifizierten Statusverbindung, auch ohne Medien. Voraussetzung sind eine bereits eingerichtete Laboridentität und das Waveshare UPS HAT (D). Nur beaufsichtigt ohne Kind testen. Die vorhandene Hardwarekonfiguration nicht unter Spannung ändern. Eine Prüfung der Zellen, Schutzschaltung oder Ladeelektronik ist nicht Bestandteil dieses Tests.

## 1. I²C prüfen

Auf dem Pi als babycam ausführen. Laut [Waveshare](https://www.waveshare.com/wiki/UPS_HAT_%28D%29) liegt der INA219 auf 0x43. Das Programm verwendet Bus 1 und lässt den MCU auf 0x2D unberührt. Revision und mechanische Passprobe T20 zuerst prüfen.

```bash
ls -l /dev/i2c-1
getent group i2c
```

Fehlt der Bus, bei ausgeschalteter Überwachung mit `sudo raspi-config` unter Interface Options I2C aktivieren. Wenn ein Neustart erforderlich ist, `sudo reboot` ausführen und nach erneuter SSH-Anmeldung beide Prüfungen wiederholen. Keine parallelen Herstellerprogramme mit Schreibzugriff auf den INA219 starten.

## 2. Installation aus dem übertragenen Ordner

Android-Überwachung trennen. Den kompletten Ordner child-client aus dem USV-Branch wie gewohnt nach /home/babycam/ kopieren. Der neue Code benötigt keine erneute Kopplung. Auf dem bereits eingerichteten Pi ausführen.

```bash
cd ~/child-client &&
grep -Fx 'version = "0.2.1.dev4"' pyproject.toml &&
test -f src/babycam/core/ups.py &&
test -f systemd/babycam-ups.service &&
test -r ~/babycam-a3b/server-1/config.json &&
sudo bash scripts/i45_mode.sh locked &&
sudo systemctl stop babycam-control@babycam.service &&
sudo bash scripts/local_services.sh stop &&
sudo bash scripts/local_services.sh update &&
sudo -u babycam-svc /opt/babycam/venv/bin/python -I /opt/babycam/control/verify_install.py --service &&
sudo bash scripts/local_services.sh check-control &&
sudo bash scripts/i45_mode.sh locked
```

Nur bei erfolgreicher Prüfung weitergehen. Erwartet werden UPS-1 und 0.2.1.dev4. Bei einer Erstinstallation mit bereits provisionierter Identität statt der Stopp- und Updatebefehle `sudo bash scripts/local_services.sh install` verwenden. Der Modus locked sperrt Medien, der Statuskanal bleibt verfügbar.

## 3. Messung und Übertragung

```bash
sudo systemctl is-active babycam-core babycam-media babycam-control@babycam babycam-ups
sudo journalctl -b -u babycam-ups -n 15 --no-pager
sudo cat /run/babycam-ups/sample.json
sudo /opt/babycam/venv/bin/python -I -m babycam.core.ups --once
```

Der einmalige Test liest direkt vom Gerät. Die Datei enthält die monotone Zeit und den gefilterten Millivoltwert. Der direkte Messwert darf vom gefilterten abweichen. Bei valid=False die folgenden Diagnosen ausführen. Der direkte Test als root ersetzt keine Prüfung unter dem Dienstkonto.

```bash
sudo systemctl status babycam-ups --no-pager -l
sudo journalctl -b -u babycam-ups --no-pager | tail -40
ls -l /dev/i2c-1
sudo i2cget -y 1 0x43 0x02 w
```

i2cget zeigt das SMBus-Wort mit vertauschter Byte-Reihenfolge. Kein erzwungener Zugriff bei belegtem Gerät. Keine Register beschreiben.

1. Android 0.2.9 (41) mit der bisherigen Signatur installieren. Bis zum passenden Build ist die Anzeige in 0.2.8 nicht verfügbar. Server 1 im Kinderclient-Dauerbetrieb verbinden. Vorschau aus lassen.
2. Nach spätestens zwei regulären Statuszyklen in der Kameraübersicht einen Wert mit ≈ erwarten. Bei 3600 mV sind es etwa 50 %. Netz und Laden bleiben unbekannt. Im Diagnoseexport unter battery_pct vergleichen.
3. Zehn Minuten in Ruhe beobachten, danach bei unveränderter Stromversorgung ein Ereignis auslösen. Keine Kontrollabbrüche. Werte mit einer unabhängigen Anzeige vergleichen, sofern vorhanden. Abweichungen unter Last und während des Ladens dokumentieren. Keinen Tiefentladetest durchführen.
4. Bei zwei provisionierten Eltern dieselbe Messung auf beiden prüfen. Wenn kein zweites Gerät zur Verfügung steht, offen lassen.

## 4. Messausfall und Wiederanlauf

Nach mindestens einem gültigen Wert bei laufender Android-Verbindung in Terminal 1 ausführen.

```bash
sudo systemctl stop babycam-ups.service
sleep 8
sudo systemctl is-active babycam-core babycam-media babycam-control@babycam
```

Android muss den alten Prozentwert verwerfen und unbekannt melden. Kontrollverbindung und Erkennung müssen weiterlaufen. Anschließend den Dienst wieder starten.

```bash
sudo systemctl start babycam-ups.service
sleep 7
sudo journalctl -b -u babycam-ups -n 10 --no-pager
sudo cat /run/babycam-ups/sample.json
```

Ein neuer Wert muss ohne erneute Kopplung erscheinen. Android trennen, Gesamtdiagnose exportieren und die Uhrzeiten aller Schritte notieren. Bei neu gestarteter Sitzung ohne jemals gültigen Messwert bleibt die Anzeige auf nicht gemessen. Zum Abschluss Überwachung trennen und Medien gesperrt lassen.

## 5. Auswertung

Je Versuch Version, Boardrevision, Messwert, Android-Anzeige, Warnung, Erholungsdauer und PASS/FAIL/OFFEN festhalten. Keine Zertifikate oder privaten Schlüssel exportieren. Die Anzeige dient der Orientierung. Sie darf keine Abschaltung oder Ladeentscheidung auslösen.

Softwaretest im Entwicklungs-Checkout mit installierten Testabhängigkeiten:

```bash
python3 -m pytest child-client/tests/test_ups.py child-client/tests/test_control.py
(cd mobile-app/android && gradle --no-daemon :app:testDebugUnitTest :app:lintDebug)
```
