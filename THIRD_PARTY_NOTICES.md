# Fremdkomponenten – vorläufiges Lizenzinventar

Stand 10.12.2026, Basiscommit `eb28cf7403f7d740d4f730905c2fbfced6cec3ab`. Technische Vorprüfung, keine vollständige Lizenz- oder Patentfreigabe. Alle Fremdlizenzen bleiben unverändert. APT, Gradle, native AARs, Python-Wheels, Container und CI-Tools können zusätzliche, transitive oder anders lizenzierte Bestandteile enthalten. Maßgeblich sind die tatsächlich bezogenen und weitergegebenen Dateien einschließlich ihrer Copyright-, NOTICE- und Lizenztexte.

## Kinderclient / Raspberry Pi

Quelle: [Installationsskript](child-client/scripts/install.sh), [Python-Projekt](child-client/pyproject.toml) und Medienpipeline. APT-Versionen auf dem Zielgerät noch inventarisieren.

| Komponente | Lizenz (Hauptlizenz / Hinweis) | Quelle |
|---|---|---|
| Python | PSF-2.0 und weitere Bestandteile | https://docs.python.org/3/license.html |
| NumPy | BSD-3-Clause; gebündelte Bibliotheken prüfen | https://numpy.org/doc/stable/license.html |
| PyYAML | MIT | https://github.com/yaml/pyyaml |
| Picamera2 | BSD-2-Clause | https://github.com/raspberrypi/picamera2 |
| rpicam-apps | BSD-2-Clause | https://github.com/raspberrypi/rpicam-apps |
| libcamera | LGPL-2.1-or-later, komponentenabhängig | https://libcamera.org/ |
| PyGObject, GStreamer/Python-GI | überwiegend LGPL-2.1-or-later | https://pygobject.gnome.org/ ; https://gstreamer.freedesktop.org/documentation/frequently-asked-questions/licensing.html |
| GStreamer base/good/bad/nice, libnice | LGPL/MPL und ggf. weitere Plugin-Lizenzen; tatsächlich installierte Plugins prüfen | https://gstreamer.freedesktop.org/ ; https://libnice.freedesktop.org/ |
| Opus | BSD-3-Clause; Patentlizenzhinweise beachten | https://opus-codec.org/license/ |
| OpenH264 (Labor) | BSD-2-Clause; Patent-/Binary-Vertrieb gesondert | https://github.com/cisco/openh264 ; https://www.openh264.org/ |
| websockets 15.0.1 (I4.2) | BSD-3-Clause, GPLv3-kompatibel. Bei Weitergabe Copyright, Bedingungen und Haftungsausschluss einschließlich optionaler nativer Beschleunigung erhalten. Keine weiteren Laufzeitpakete des Wheels erforderlich. | https://pypi.org/project/websockets/15.0.1/ (Originaltext wie beim Simulator) |
| cryptography | Apache-2.0 OR BSD-3-Clause; native Anteile prüfen | https://cryptography.io/ |
| ALSA-Werkzeuge, i2c-tools, Git | GPL bzw. gemischte Paketlizenzen; eigenständige Programme | tatsächliche Debian-/Pi-Paketcopyrights |
| Avahi | überwiegend LGPL-2.1-or-later; Paketdetails prüfen | https://avahi.org/ |
| Linux/Raspberry Pi OS | Kernel GPL-2.0-only mit Ausnahmen, Benutzerland/Firmware gemischt | https://www.kernel.org/ ; https://www.raspberrypi.com/software/ |
| NetworkManager / BlueZ (geplant) | GPL/LGPL, komponentenabhängig | https://networkmanager.dev/ ; https://www.bluez.org/ |
| setuptools, wheel, pytest, Ruff (Build/Test) | MIT (weitere Bestandteile prüfen) | jeweilige Paketmetadaten |

## Android

Quelle: [Gradle-Builddatei](mobile-app/android/app/build.gradle.kts).

| Komponente | Version | Lizenz / Status |
|---|---|---|
| Java-WebSocket | 1.6.0 | MIT, Originaltext archiviert |
| SLF4J (API/nop) | 2.0.16 | MIT, Originaltext archiviert |
| Gson | 2.13.2 | Apache-2.0, Originaltext archiviert |
| io.github.webrtc-sdk:android | 150.7871.09 | SDK-Wrapper MIT; nativer WebRTC-Code BSD-3-Clause und weitere Lizenzen; exakte AAR-/native NOTICE-/PATENTS-Prüfung offen |
| Kotlin | 2.1.21 | Apache-2.0; Originaltext archiviert, Runtime-Drittbestandteile prüfen |
| JUnit (Test) | 4.13.2 | EPL-1.0, Originaltext archiviert; weitere Testabhängigkeiten prüfen |
| Gradle / AGP / Android SDK / JDK | Build-Werkzeuge | jeweilige Lizenz- und SDK-Nutzungsbedingungen, keine pauschale Übertragung auf die App |

Der Upstream-WebRTC-Lizenztext aus dem Spiegel ist eine Referenz, kein Nachweis des exakten nativen Builds. Originale des konkreten AAR, alle eingebetteten nativen Bibliotheken, BSD-/Apache-/sonstige Hinweise und eventuelle zusätzliche Quellcodepflichten müssen noch ermittelt werden. Kopien der bisher verfügbaren direkten Lizenztexte befinden sich auch in den APK-Assets. Eine sichtbare Lizenzseite in der App und die vollständige Prüfung des APK-Inhalts sind offen.

## Relay und Simulator

Quelle: [Relay Dockerfile](server/Dockerfile), [Simulator requirements](simulator/requirements.txt).

| Komponente | Version | Lizenz / Status |
|---|---|---|
| coturn | 4.19.2, Commit 32d62f3be6180bd9e870e5d5bb4c047075b4627c | BSD-3-Clause; Originaltext im Repository und bereits im Relay-Image vorgesehen |
| aiohttp | APT-Version | Apache-2.0, zusätzliche Lizenzanteile prüfen |
| OpenSSL | 3.x, APT-Version | Apache-2.0 |
| libevent | APT-Version | BSD-3-Clause und weitere Hinweise |
| SQLite | APT-Version | Public Domain, Verpackungsbestandteile prüfen |
| Debian Trixie Slim / Python Slim | Image-Digests offen | viele Paketlizenzen, tatsächliche Image-SBOM und Debian-Copyrights prüfen |
| websockets | 15.0.1 | BSD-3-Clause, Originaltext archiviert |
| cryptography | 46.0.4 | Apache-2.0 OR BSD-3-Clause; Originale archiviert, gebündelte OpenSSL-/Rust-Komponenten prüfen |
| zeroconf | 0.154.0 | LGPL-2.1-or-later, Originaltext einschließlich historischer Hinweise archiviert |

Die in [LICENSES/](LICENSES/README.md) archivierten Texte sind eine Teilmenge. Keine Freigabe aller transitiven Bestandteile. Bei Weitergabe vollständige Originaltexte, Urheberrechts- und NOTICE-Dateien mitliefern, Copyleft- und ggf. Installations-/Relinking-Informationen sowie korrespondierenden Quellcode für die tatsächlich weitergegebenen Versionen bereitstellen. Keine pauschale GPL-/AGPL-Neulizenzierung des Betriebssystems oder coturn. H.264-Patentfragen siehe [docs/LICENSING.md](docs/LICENSING.md).

A3b (10.12.2026): keine neuen Maven-/Pip-Abhängigkeiten; bestehende GStreamer/libnice/OpenH264/Opus-Pakete, System-Python/OpenSSL und cryptography aus dem bisherigen Simulator-PKI-Profil werden im synthetischen Sender/CI kombiniert. Exakte Systempaketversionen, native Lizenztexte und H.264-Patente vor Weitergabe weiterhin prüfen. Eigener Laborcode unter GPL-3.0-or-later; keine Änderung am AGPL-Relay.

### D10c – Native RTP-Prüfung

Dynamische Nutzung des vorhandenen GStreamer-Core (LGPL-2.1-or-later)
und POSIX-Threads des Systems. Keine eingebetteten Fremdquellen.
Build über CMake, pkg-config und C11-Compiler aus der Distribution.
Vor Weitergabe konkrete Paketversionen, transitive Bibliotheken und
Lizenztexte des Zielsystems inventarisieren und prüfen.

### N4 – optionaler C-Audiopfad

Dynamische Einbindung der Systembibliotheken alsa-lib (libasound2-dev,
LGPL-2.1-or-later, https://www.alsa-project.org/) und GstApp aus
GStreamer Base (libgstreamer-plugins-base1.0-dev, ab 1.20,
LGPL-2.1-or-later, https://gstreamer.freedesktop.org/). Keine Fremdquellen
eingebettet. Vor Weitergabe konkrete Zielpakete, transitive Komponenten,
Plugin-Lizenzen und LGPL-Hinweise einschließlich Austauschbarkeit prüfen.
Opus-Encoder und Plugin-Auswahl bleiben gleich.
