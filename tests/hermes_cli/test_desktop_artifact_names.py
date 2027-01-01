"""The launcher must find the app under the name electron-builder actually gives it.

Host-specific layouts are tested on their own OS lane, not by faking ``sys.platform``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from hermes_cli import main_desktop
from hermes_cli.desktop_names import build_family, is_mac_executable, mac_executable
from hermes_cli.main_desktop import _desktop_packaged_executable

REPO = Path(__file__).resolve().parents[2]
NAMES = ["Liaq", "Hermes", "Liaq Light", "Liaq Agent", "Liaq Canary", "Liaq 1a2b3c4"]


def _build(desktop: Path, relative: str) -> Path:
    exe = desktop / "release" / relative
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"app")
    return exe


@pytest.mark.platforms("linux")
@pytest.mark.parametrize("name", [*NAMES, "hermes"])
def test_finds_linux_builds(tmp_path, name):
    _build(tmp_path, "linux-unpacked/chrome-sandbox")
    exe = _build(tmp_path, f"linux-unpacked/{name}")
    assert _desktop_packaged_executable(tmp_path) == exe


@pytest.mark.platforms("linux")
def test_linux_prefers_the_host_architecture_over_the_current_name(tmp_path, monkeypatch):
    monkeypatch.setattr(main_desktop, "native_arch", lambda: "x86_64")
    legacy = _build(tmp_path, "linux-unpacked/hermes")
    _build(tmp_path, "linux-arm64-unpacked/Liaq")
    assert _desktop_packaged_executable(tmp_path) == legacy


@pytest.mark.platforms("macos")
@pytest.mark.parametrize("name", NAMES)
def test_finds_macos_builds(tmp_path, name):
    exe = _build(tmp_path, f"mac-arm64/{name}.app/Contents/MacOS/{name}")
    assert _desktop_packaged_executable(tmp_path) == exe


@pytest.mark.platforms("windows")
@pytest.mark.parametrize("name", [*NAMES, "liaq-canary", "liaq-light-canary", "liaq-1a2b3c4"])
def test_finds_windows_builds(tmp_path, name):
    exe = _build(tmp_path, f"win-unpacked/{name}.exe")
    assert _desktop_packaged_executable(tmp_path) == exe


@pytest.mark.platforms("windows")
def test_windows_prefers_a_runnable_pre_rename_build_over_a_foreign_current_one(tmp_path, monkeypatch):
    legacy = _build(tmp_path, "win-unpacked/Hermes.exe")
    _build(tmp_path, "win-arm64-unpacked/Liaq.exe")
    monkeypatch.setattr(main_desktop, "_expected_windows_pe_machines", lambda: {0x8664})
    monkeypatch.setattr(main_desktop, "_pe_machine_or_none", lambda p: 0x8664 if p == legacy else 0xAA64)
    assert _desktop_packaged_executable(tmp_path) == legacy


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
@pytest.mark.parametrize("variant", ["", "light", "bundled"])
@pytest.mark.parametrize("build", [{}, {"HERMES_PAYLOAD_TAG": "canary.20260101T000000Z-v1.2.3"},
                                   {"HERMES_BUILD_COMMIT": "1a2b3c4" + "0" * 33}])
def test_every_build_identity_name_is_recognised(variant, build):
    script = ("const i = require('./apps/desktop/product-identity.cjs');"
              "process.stdout.write(JSON.stringify([i.displayName, i.windowsExecutableName]))")
    env = {"PATH": os.environ["PATH"], "HERMES_DESKTOP_VARIANT": variant, **build}
    out = subprocess.run(["node", "-e", script], cwd=REPO, capture_output=True, text=True, encoding="utf-8",
                         timeout=60, check=True, env=env)
    assert [build_family(name) for name in json.loads(out.stdout)] == ["Liaq", "Liaq"]


@pytest.mark.parametrize("name", ["chrome-sandbox", "Liaq Helper", "Liaq-Setup", "hermes-helper"])
def test_other_files_are_not_mistaken_for_the_app(name):
    assert build_family(name) is None


@pytest.mark.parametrize("name", ["Liaq", "Liaq Light"])
def test_installed_hermes_bundle_updated_in_place_resolves_the_new_executable(tmp_path, name):
    macos = tmp_path / "Hermes.app" / "Contents" / "MacOS"
    macos.mkdir(parents=True)
    (macos / name).write_bytes(b"app")
    assert mac_executable(tmp_path / "Hermes.app") == macos / name
    assert is_mac_executable((macos / name).as_posix())
