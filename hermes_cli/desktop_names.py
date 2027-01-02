"""File names of the packaged desktop app.

electron-builder names the app after its build identity (apps/desktop/product-identity.cjs): ``Liaq``,
``Liaq Light`` or ``Liaq Agent``, plus ``Canary`` or a seven-character commit. Windows canary and commit
executables use the CLI spelling (``liaq-canary.exe``). Builds made before the rename say ``Hermes``,
so lookups try the current family first, then the legacy one.
"""

from __future__ import annotations

import re
from pathlib import Path

APP_NAMES = ("Liaq", "Hermes")  # families, current first

_BUILD_NAME = re.compile(
    r"(?P<app>Liaq|Hermes)(?: Light| Agent)?(?: Canary| [0-9a-f]{7})?"
    r"|(?P<cli>liaq|hermes)(?:-light)?(?:-canary|-[0-9a-f]{7})?"
)


def build_family(name: str) -> str | None:
    """``"Liaq"`` or ``"Hermes"`` when *name* (no extension) is a build's executable or bundle name."""
    match = _BUILD_NAME.fullmatch(name)
    return (match["app"] or match["cli"].title()) if match else None


def mac_executable(app: Path) -> Path:
    """The main executable inside *app*. The bundle's folder name does not decide it: an update
    copies a ``Liaq`` build over an installed ``Hermes.app`` and keeps that path."""
    macos = app / "Contents" / "MacOS"
    found = [p for p in macos.glob("*") if build_family(p.name) and p.is_file()]
    found.sort(key=lambda p: (APP_NAMES.index(build_family(p.name)), p.name != app.stem, p.name))
    return found[0] if found else macos / APP_NAMES[0]


def is_mac_executable(exe: str) -> bool:
    bundle_dir, separator, name = exe.rpartition("/Contents/MacOS/")
    return bool(separator and bundle_dir.endswith(".app") and build_family(name))
