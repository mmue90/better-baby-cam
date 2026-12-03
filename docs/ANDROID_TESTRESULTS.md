# Android – manuelle Testergebnisse

## Testlauf 01 – 03.12.2026

- App: 0.1.0-alpha.1, [GitHub-Prerelease](https://github.com/mmue90/better-baby-cam/releases/tag/android-v0.1.0-alpha.1).
- Quelle: Rückmeldung des Nutzers, keine unabhängige Messung.
- Aufbau: reales Android-Smartphone, lokale In-Process-Simulation zweier Kinderclients. Gerätemodell, Android-Version, genaue Testzeit, Alarmzeitmessungen, Wiederholungszahl und Logs nicht angegeben.
- CI: [Android](https://github.com/mmue90/better-baby-cam/actions/runs/47028860021) und [Python](https://github.com/mmue90/better-baby-cam/actions/runs/47028859909) erfolgreich, Release veröffentlicht. Node.js-20-/setup-java-v4-Warnungen bleiben Wartungsaufgabe.

| Manueller Teiltest | Ergebnis laut Nutzer |
|---|---|
| Benachrichtigung bei gesperrtem Display | Bestanden |
| Akustischer Alarm bei gesperrtem Display | Bestanden |
| Vibrationsalarm | Offen |
| Verbindungswarnung | Bestanden |
| Verbindungsalarm | Bestanden |
| Wiederverbindung | Bestanden |
| ACK-Ausfall | Bestanden |
| Sensorfehler | Bestanden |
| Mehrkameraüberwachung | Bestanden |
| Hintergrundbetrieb über 30 Minuten | Offen |
| Energiesparmodus | Bestanden |
| Beenden des Testdienstes | Bestanden |

Bilanz: 10 bestanden, 0 gemeldete Fehler, 2 offen. Die Aussagen bestätigen qualitative Teilfunktionen, keine gemessenen 4-/6-s-Grenzwerte. Keine echte WLAN-Verbindung, Medien, Authentifizierung oder OS-/OEM-Matrix getestet. Doze nicht allein durch Energiesparmodus nachgewiesen. Keine vollständige Abnahme eines Systemtestfalls oder Freigabe zur Überwachung eines Kindes.

## Nacharbeit

Vibration und mindestens 30 Minuten Hintergrundbetrieb prüfen; Modell/Android-Version und Messprotokoll ergänzen. Für den Langzeittest nach 30 Minuten bei gesperrtem Display einen verzögerten simulierten Ausfall auslösen (dafür kurz entsperren und erneut sperren; dies ist kein Nachweis eines ununterbrochenen Doze-Tests). Alternativ vor dem Sperren einen verzögerten Ausfall auslösen und den Alarm nach längerer Sperrzeit kontrollieren; das misst nicht einen erst nach 30 Minuten auftretenden Ausfall. Für reproduzierbare Langzeittests eine frei wählbare Ausfallverzögerung in späterer Laborversion vorsehen. Keine Daueralarmierung unbeaufsichtigt.
