# GPIO-Belegung -- Kinderclient

Version 0.1.1 -- vorgeschlagen, nicht elektrisch verifiziert. BCM-Nummern.

  Funktion    BCM   Pin
  ----------- ----- -----
  I²C SDA     2     3
  I²C SCL     3     5
  I²S BCLK    18    12
  I²S WS      19    35
  I²S DIN     20    38
  Pairing     17    11
  Shutdown    27    13
  LED grün    22    15
  LED rot     23    16
  IR enable   24    18

GPIO21 reservieren. INMP441 VDD 3,3 V, L/R an GND (links), gemeinsame Masse. VEML7700 3,3 V kompatibles Breakout, I²C 0x10. UPS I²C 0x43 (INA219) und 0x2D (MCU) nur Kandidaten, Revision/Logikpegel prüfen. USV direkt über Pogo-Pins anschließen (D02 beschlossen, nicht getestet): Pin 2 = 5 V, Pin 9 = GND, Pin 3 = SDA, Pin 5 = SCL. Keine parallelen 5-V-Einspeisungen; mechanische Passprobe T20 und elektrische Prüfung vor Inbetriebnahme. Separate USB-/I²C-Verkabelung nur als Rückfalloption. Taster gegen GND mit Pull-up; LEDs je 1 kΩ. Pairing 3 bis unter 8 s, BLE-Setup ab 8 s, Shutdown ab 3 s, beide ab 15 s Werksreset; Aktionen erst bei Loslassen eindeutig auslösen. Reset löscht Peer-Zulassungen.

IR-Laboraufbau: 5 V → PTC → vier parallele Zweige mit je 120 Ω und zwei TSAL6400 in Reihe → AO3400A Low-Side → GND. Gate GPIO24 über 100 Ω, 10 kΩ Pulldown; 470 µF und 100 nF an Versorgung. Nominell 20 mA je Zweig bei Vf 1,3 V, ca. 0,4 W gesamt. Worst-case Strom, thermische und optische Sicherheit prüfen. Keine Freigabe am Kind. Elternclient-Belegung offen.

Audio-Laborkandidat 03.12.2026: adau7002-simple als reines Capture-Overlay prüfen; keine Pinänderung. INMP441 links, 3,3 V. BCM21 (physischer Pin 40) bleibt reserviert. googlevoicehat-soundcard nicht zusätzlich aktivieren (belegt BCM16). Siehe CHILD_AUDIO.md; elektrische und Treiberprüfung offen.

## R23 – Bluetooth-Setup (beschlossen, 07.12.2026; nicht getestet)

Keine neue GPIO-Belegung oder Hardwareänderung nötig. Bestehende Pairing-Taste BCM17: kurz für Statusanzeige, 3 bis unter 8 s für Kopplung, ab 8 s für BLE-Setup (ersetzt den bisherigen allgemeinen WLAN-Setup-Auslöser); Shutdown BCM27 ab 3 s und beide Tasten ab 15 s Reset unverändert. Erst bei Loslassen eindeutig auslösen, Kombination priorisieren, keine versehentliche Einzelaktion; bestehende Alarmanzeige nicht verdecken. 120 s Anmeldefenster, max. 10 min aktive authentifizierte Setup-Sitzung, maximal eine administrative BLE-Sitzung. LED-Muster, Entprellung und genaue Grenz-/Kombinationsbehandlung noch spezifizieren und testen. Kein zusätzlicher Setup-AP für R23 beschlossen; R05 bleibt bestehen.

UPS-2 verwendet die vorhandenen SDA/SCL-Pins auf Bus 1, ausschließlich INA219 an 0x43 gemäß [Hersteller](https://www.waveshare.com/wiki/UPS_HAT_%28D%29). Spannungsübertragung bestätigt, Stromrichtung offen. Kein Zugriff auf den MCU, keine weiteren Pins.
