"""Liaq must install and repair itself from its own repository, never upstream."""
import re
from pathlib import Path

import pytest

from hermes_cli.source_releases import LIAQ_REPOSITORY, install_script_url

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("name", ["install.sh", "install.ps1"])
def test_liaq_repair_url_is_liaq_repository(monkeypatch, name):
    monkeypatch.setenv("_LIAQ_COMMAND", "1")
    assert install_script_url(name) == (
        f"https://raw.githubusercontent.com/{LIAQ_REPOSITORY}/main/scripts/{name}")


# The desktop and bootstrap installer pass no --product and build their own URL; these are
# cross-language contracts that only the source can show from Python.
@pytest.mark.parametrize("path, default", [
    ("scripts/install.sh", r'PRODUCT="\$\{HERMES_INSTALL_PRODUCT:-liaq\}"'),
    ("scripts/install.ps1", r'else \{ "liaq" \}'),
    ("apps/desktop/electron/bootstrap-runner.ts", LIAQ_REPOSITORY + r"/\$\{ref\}"),
    ("apps/bootstrap-installer/src-tauri/src/install_script.rs", LIAQ_REPOSITORY + r"/\{\}"),
])
def test_installers_default_to_liaq(path, default):
    assert re.search(default, (ROOT / path).read_text(encoding="utf-8"))
