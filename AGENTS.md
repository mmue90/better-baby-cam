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

- Bei Änderungen an der ausgelieferten Android-App im selben PR `prototypeVersion` und `prototypeVersionCode` in `mobile-app/android/gradle.properties` erhöhen. Gegen `main` und bereits veröffentlichte Versionen prüfen, damit jede neue APK für Obtainium eine höhere Version erhält. Versionswechsel im CHANGELOG dokumentieren.

## Lizenzrichtlinie (beschlossen, 10.12.2026)

- COPYRIGHT.md und docs/LICENSING.md beachten: eigener Code GPL-3.0-or-later, eigener server/-Code AGPL-3.0-or-later, eigene Dokumentation CC-BY-SA-4.0. Fremdlizenzen nicht ersetzen, Originalhinweise erhalten.
- Bei neuen Abhängigkeiten Lizenz, genaue Version, Herkunft, transitive/native Bestandteile, Kompatibilität und Weitergabepflichten prüfen; THIRD_PARTY_NOTICES.md aktualisieren. Unklare Lizenzen und Codec-/Patentfragen vor Weitergabe klären. Keine automatische Freigabe aus SBOM/CI ableiten.
- Bei Weitergabe korrespondierenden Quellcode und erforderliche Informationen/Lizenztexte bereitstellen; bei modifiziertem AGPL-Netzwerkbetrieb Quellcodeangebot gemäß § 13 prüfen. Keine Releases oder Veröffentlichung vertraulicher Daten ohne Freigabe.
