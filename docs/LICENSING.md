# Lizenzkonzept und Prüfverfahren

Nutzerentscheidung 10.12.2026: eigener Code GPL-3.0-or-later, eigener Relay-/Signaling-Server AGPL-3.0-or-later, eigene Dokumentation CC-BY-SA-4.0. Kommerzielle Verwendung durch Dritte zulässig. Geltungsbereich siehe [COPYRIGHT.md](../COPYRIGHT.md). Fremdlizenzen bleiben unverändert; [Inventar](../THIRD_PARTY_NOTICES.md).

## Konsequenzen für Entwicklung und Vertrieb

- GPLv3: bei Weitergabe erfasster Objekt-/Binärformen vollständigen korrespondierenden Quellcode samt erforderlichen Build-/Installationsinformationen gemäß Lizenz bereitstellen. Bei erfassten User Products ggf. Installation Information nach § 6; keine pauschale Verpflichtung zur Veröffentlichung interner Änderungen.
- AGPLv3 § 13: modifizierte Netzwerkversion muss allen damit über ein Netzwerk interagierenden Nutzern ein deutlich sichtbares Angebot zum kostenlosen Bezug des korrespondierenden Quellcodes machen. Vor externem Betrieb Verfahren für Relay-Nutzer (z. B. klarer Hinweis in Client/Anmeldeoberfläche und zugängliche versionsgebundene Quellcode-URL) implementieren und prüfen. Ein privates GitHub-Repository ohne Zugriff für betroffene Nutzer reicht dafür nicht. Auch die Weitergabepflichten gelten. Kein automatischer Quellcode-Endpunkt/Netzwerkprotokollwechsel in diesem Lizenz-PR.
- LGPL: Originaltexte und bei Weitergabe erforderlichen Quellcode bereitstellen; Austausch/Relinking und Bedingungen der jeweiligen Version sicherstellen. Eigenständige GPL-Systemprogramme sind nicht automatisch Teil des eigenen abgeleiteten Werks. GPL-2.0-only-Bibliotheken können mit GPLv3 inkompatibel sein; Apache-2.0 ist mit GPLv3, nicht pauschal mit GPLv2-only kompatibel. Keine pauschale Freigabe aller GStreamer-Plugins.
- CC BY-SA: bei Weitergabe eigene Doku mit Namensnennung, Lizenz und Änderungskennzeichnung; Bearbeitungen unter gleicher bzw. kompatibler Lizenz. Keine Lizenzierung fremder Marken, Daten oder Materialien.
- Keine zusätzlichen Nutzungseinschränkungen (z. B. Noncommercial) für GPL/AGPL/CC-lizenzierte Teile. Produktsicherheitswarnungen sind keine Zusatzbeschränkung der Lizenz.
- Rechte an externen Beiträgen beachten. Inbound=outbound gemäß CONTRIBUTING.md; kein CLA vereinbart. Alternative Lizenzierung nur bei vorhandenen Rechten.
- H.264: Softwarelizenz ist nicht Patentlizenz. Raspberry-Pi-Hardwareencoder, OpenH264-Build/Distribution, Android-Decoder, Länder und kommerzielle AVC-Patentpoolpflichten vor Vertrieb prüfen. Referenz: https://www.via-la.com/licensing-2/avc-h-264/ und https://www.openh264.org/ . Opus-Patenthinweise ebenfalls erhalten. Keine Aussage über konkrete Gebühren oder Abdeckung.

## Neue Abhängigkeiten

Permissive Lizenzen (MIT/BSD/Apache-2.0/ISC/PSF/Zlib) sind Kandidaten für reguläre Aufnahme, nicht automatisch freigegeben. LGPL/MPL/EPL, GPL-/AGPL-Bestandteile, Mehrfachlizenzierung, GPL-2.0-only und native Codecs einzeln auf Kompatibilität und Verteilung prüfen. Unbekannte, proprietäre oder nichtkommerzielle Lizenzen vor Übernahme klären. Neue Abhängigkeiten mit Version, Quelle, Lizenz, erforderlichen Hinweisen und Transitivprüfung im Inventar dokumentieren.

## Automatisierte Prüfung

Workflow `.github/workflows/licensing.yml` erzeugt SPDX-JSON-SBOMs des Checkout und der tatsächlich im CI installierten Python-Umgebungen (Kinderclient-Dev, Simulator), prüft die Projektlizenzkopien und markiert unklare bzw. nicht in der kleinen permissiven Liste enthaltene Lizenzangaben zur manuellen Prüfung. Manuell optional Container bauen und gebaute Images inventarisieren (keine Veröffentlichung). Android-CI exportiert den Gradle-Release-Runtime-Abhängigkeitsbaum und prüft Lizenzassets in der Debug-APK. Syft- und Actions-Versionen gepinnt; Berichte sind keine juristische Kompatibilitätsentscheidung. Kein Auto-Merge, kein Release oder Deployment durch Lizenz-CI.

Lokale Prüfung auf dem Zielgerät (ohne Geheimnisse exportieren):
```bash
dpkg-query -W -f='${binary:Package}\t${Version}\n'
/opt/babycam/venv/bin/python -m pip inspect
gst-inspect-1.0 --version
```
Für tatsächlich genutzte GStreamer-Elemente Plugin-Datei und Lizenz via gst-inspect-1.0 sowie Paketzuordnung/copyright prüfen. Debian-Paketquelltexte und /usr/share/doc/<package>/copyright für die exakten Paketversionen sichern. Für das Android-AAR POM, META-INF, native .so, eingebettete NOTICE/PATENTS und alle transitive Bestandteile prüfen; für die endgültige APK/Container/Installationspakete eine artefaktbezogene SBOM und Lizenz-/Source-Bundle erstellen. Die GitHub-CI-Umgebung ersetzt nicht die Zielhardware.

## Freigabepunkte vor externer Verbreitung oder Betrieb

1. Rechteinhaber und Herkunft vorhandener eigener bzw. beigetragener Dateien prüfen; keine fremden oder vertraulichen Daten automatisch freigeben.
2. Tatsächliche Versionen, Image-Digests, AAR-/APK-Inhalt, SBOM, vollständige Copyright-/NOTICE-Dateien, Copyleft-/Quellcode- und ggf. Installationsinformationen dokumentieren; Quellcode für Empfänger erreichbar halten.
3. AGPL-Quellcodeangebot für modifizierte Netzwerkversionen und Zugang ohne private GitHub-Berechtigung prüfen.
4. App-Lizenzseite, vollständige Lizenzbundle und Veröffentlichungspfad der korrespondierenden Quellen fertigstellen; bestehende Labor-Releases und Sichtbarkeit nicht automatisch ändern.
5. H.264-Patentprüfung sowie rechtliche und Produktsicherheitsfreigabe vor Vermarktung. Keine dieser Freigaben ist durch den Lizenz-Commit bestätigt.

Status: Lizenzmodell beschlossen und Texte/Metadaten vorbereitet; vollständige Fremdlizenzprüfung, App-Lizenzseite, AGPL-Netzwerk-Quellcodeangebot, Release-Source-Bundle und Patentprüfung offen. Keine Hardwareänderung.
