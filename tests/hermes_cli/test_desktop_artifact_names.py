"""The launcher must find the app under the name electron-builder actually gives it."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hermes_cli import main_desktop
from hermes_cli.desktop_names import APP_NAMES, is_mac_executable, mac_executable
from hermes_cli.main_desktop import _desktop_packaged_executable

REPO = Path(__file__).resolve().parents[2]
LAYOUTS = {
    "linux": "linux-unpacked/{name}",
    "win32": "win-unpacked/{name}.exe",
    "darwin": "mac-arm64/{name}.app/Contents/MacOS/{name}",
}


def _build(desktop: Path, platform: str, name: str) -> Path:
    exe = desktop / "release" / LAYOUTS[platform].format(name=name)
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"app")
    return exe


@pytest.mark.parametrize("platform", LAYOUTS)
@pytest.mark.parametrize("name", ["Liaq", "Hermes"])
def test_finds_current_and_pre_rename_builds(tmp_path, monkeypatch, platform, name):
    exe = _build(tmp_path, platform, name)
    monkeypatch.setattr(sys, "platform", platform)
    assert _desktop_packaged_executable(tmp_path) == exe


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_first_lookup_name_is_the_one_the_build_uses():
    script = "process.stdout.write(JSON.stringify(require('./apps/desktop/product-identity.cjs').displayName))"
    out = subprocess.run(["node", "-e", script], cwd=REPO, capture_output=True, text=True, check=True,
                         env={"PATH": __import__("os").environ["PATH"]})
    assert json.loads(out.stdout) == APP_NAMES[0]


def test_installed_hermes_bundle_updated_in_place_resolves_the_new_executable(tmp_path):
    macos = tmp_path / "Hermes.app" / "Contents" / "MacOS"
    macos.mkdir(parents=True)
    (macos / "Liaq").write_bytes(b"app")
    assert mac_executable(tmp_path / "Hermes.app") == macos / "Liaq"
    assert is_mac_executable((macos / "Liaq").as_posix())


def test_windows_prefers_a_runnable_pre_rename_build_over_a_foreign_current_one(tmp_path, monkeypatch):
    legacy = _build(tmp_path, "win32", "Hermes")
    foreign = tmp_path / "release" / "win-arm64-unpacked" / "Liaq.exe"
    foreign.parent.mkdir(parents=True)
    foreign.write_bytes(b"app")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(main_desktop, "_expected_windows_pe_machines", lambda: {0x8664})
    monkeypatch.setattr(main_desktop, "_pe_machine_or_none", lambda p: 0x8664 if p == legacy else 0xAA64)
    assert _desktop_packaged_executable(tmp_path) == legacy
