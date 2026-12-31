"""Every tracked module must parse on the oldest Python in ``requires-python``.

The suite runs on a newer interpreter, which accepts syntax the floor rejects (PEP 701
f-strings, for one), so ask ruff to check against the floor in ``ruff.toml``.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("ruff") is None, reason="ruff not installed")
def test_no_syntax_newer_than_the_supported_floor():
    result = subprocess.run(
        ["ruff", "check", "--config", "ruff.toml", "--select", "E9", "--output-format", "concise", "."],
        cwd=REPO, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
