"""Prüft Lizenzkopien und markiert SBOM-Lizenzangaben für manuelles Review."""
# SPDX-License-Identifier: GPL-3.0-or-later

import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PERMISSIVE = {
    "MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC",
    "PSF-2.0", "Zlib", "CC0-1.0",
}


def check_project() -> None:
    gpl = (ROOT / "LICENSE").read_bytes()
    agpl = (ROOT / "server/LICENSE").read_text(encoding="utf-8")
    cc = (ROOT / "docs/LICENSE").read_text(encoding="utf-8")
    assert b"GNU GENERAL PUBLIC LICENSE" in gpl
    assert b"END OF TERMS AND CONDITIONS" in gpl
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in agpl
    assert "Remote Network Interaction" in agpl
    assert "Attribution-ShareAlike 4.0 International" in cc
    assets = ROOT / "mobile-app/android/app/src/main/assets/licenses"
    for path in (
        ROOT / "child-client/LICENSE",
        ROOT / "simulator/LICENSE",
        assets / "GPL-3.0-or-later.txt",
    ):
        assert path.read_bytes() == gpl, f"Lizenzkopie weicht ab: {path}"
    for directory, expected in (
        (assets, {"Java-WebSocket-1.6.0.txt", "slf4j-2.0.16.txt", "gson-2.13.2.txt",
                  "webrtc-sdk-android-150.7871.09-wrapper.txt",
                  "webrtc-upstream-reference.txt", "kotlin-2.1.21.txt"}),
        (ROOT / "simulator/licenses", {"websockets-15.0.1.txt",
                  "cryptography-46.0.4-LICENSE.txt", "cryptography-46.0.4-APACHE.txt",
                  "cryptography-46.0.4-BSD.txt", "zeroconf-0.154.0.txt"}),
    ):
        assert expected <= {path.name for path in directory.glob("*.txt")}
        for path in directory.glob("*.txt"):
            if path.name not in {"GPL-3.0-or-later.txt", "README.txt"}:
                assert path.read_bytes() == (
                    ROOT / "LICENSES" / path.name
                ).read_bytes(), f"Fremdlizenzkopie weicht ab: {path}"
    project = tomllib.loads(
        (ROOT / "child-client/pyproject.toml").read_text(encoding="utf-8")
    )["project"]
    assert project["license"] == "GPL-3.0-or-later"
    assert "LICENSE" in project["license-files"]
    for path in ("COPYRIGHT.md", "THIRD_PARTY_NOTICES.md", "docs/LICENSING.md"):
        assert (ROOT / path).stat().st_size > 0
    print("Projektlizenz-Konsistenz geprüft.")


def report(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    packages = data.get("packages", [])
    print(f"SBOM {path.name}: {len(packages)} Paketdatensätze")
    if not packages:
        print("REVIEW: Keine Pakete erkannt; Scan-Abdeckung prüfen.")
    for package in packages:
        declared = package.get("licenseDeclared") or "NOASSERTION"
        concluded = package.get("licenseConcluded") or "NOASSERTION"
        if declared not in PERMISSIVE or concluded not in PERMISSIVE:
            name = package.get("name", "?")
            version = package.get("versionInfo", "?")
            print(f"REVIEW: {name} {version}: declared={declared}; concluded={concluded}")
    print("Hinweis: Auch nicht markierte Komponenten sind nicht rechtlich freigegeben.")


if __name__ == "__main__":
    check_project()
    for arg in sys.argv[1:]:
        report(Path(arg))
