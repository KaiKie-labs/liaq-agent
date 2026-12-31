"""File names of the packaged desktop app.

electron-builder names the app ``Liaq`` (apps/desktop/product-identity.cjs). Builds made
before the rename are ``Hermes``, so lookups try the current name first, then the legacy one.
"""

from __future__ import annotations

from pathlib import Path

APP_NAMES = ("Liaq", "Hermes")


def mac_executable(app: Path) -> Path:
    """The main executable inside *app*. The bundle's folder name does not decide it: an update
    copies a ``Liaq`` build over an installed ``Hermes.app`` and keeps that path."""
    macos = app / "Contents" / "MacOS"
    return next((macos / name for name in APP_NAMES if (macos / name).is_file()), macos / APP_NAMES[0])


def is_mac_executable(exe: str) -> bool:
    return exe.endswith(tuple(f"/Contents/MacOS/{name}" for name in APP_NAMES))
