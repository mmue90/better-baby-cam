# Arbeitsanweisungen für Entwicklungsagenten

- Antworten, Dokumentation und Codekommentare auf Deutsch; Bezeichner auf Englisch.
- Vor Änderungen docs/REQUIREMENTS.md, docs/ARCHITECTURE.md, docs/DECISIONS.md, docs/SECURITY.md und relevante Schnittstellen lesen. Anforderungen haben Vorrang; Widersprüche melden.
- D02, D11, D12 und D16 sind beschlossen; Validierungsstand siehe Register und Testprotokolle. R22/R23 und ihr Grundkonzept sind ebenfalls beschlossen; R24 ist ausdrücklich zurückgestellt und nicht im aktuellen Entwicklungs- oder Abnahmeumfang. Andere Entwurfsentscheidungen nicht ohne Nutzerfreigabe als beschlossen markieren.
- Modular entwickeln, Hardwarezugriffe abstrahieren, Ressourcenbedarf gering halten. Keine Cloud-Pflicht, keine standardmäßige Medienaufzeichnung.
- Keine eigenen Kryptoprimitiven; sicherheitskritische Architekturänderungen vor Umsetzung erläutern.
- Fehler sichtbar machen, niemals simulierte Gesundheit als reale Betriebsbereitschaft ausgeben.
- Neue Funktionen mit reproduzierbaren Tests absichern. Software-, Integrations- und Hardwaretests getrennt dokumentieren. Nicht ausgeführte Tests nicht als bestanden markieren.
- Betroffene Anforderungen, GPIO, Stücklisten, Protokoll, TODO und CHANGELOG konsistent halten. IDs nicht wiederverwenden; vor Vergabe auch parallele Aufgabenbranches prüfen. Historische ID-Migration siehe DECISIONS.md.
- Keine Geheimnisse, privaten Schlüssel, WLAN-Daten oder realen Babyaufnahmen einchecken oder protokollieren.
- Auf einem Aufgabenbranch arbeiten; kein Merge nach main, kein Release, kein Deployment ohne Freigabe. Keine destruktiven Git-Befehle.
- Änderungen, Testresultate und offene Risiken abschließend nennen. Kein Einsatz am Kind vor dokumentierter Validierung.
