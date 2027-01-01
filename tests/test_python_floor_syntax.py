"""Every tracked module must parse on the oldest Python in ``requires-python``.

The suite runs on a newer interpreter, which accepts syntax the floor rejects (PEP 701
f-strings, for one), so ask ruff to check against the floor in ``ruff.toml``.
"""

import subprocess
from pathlib import Path

import pytest

from hermes_platform.resolver.core import locate_command

REPO = Path(__file__).resolve().parents[1]


RUFF = locate_command("ruff")


@pytest.mark.skipif(not RUFF.found, reason="ruff not installed")
def test_no_syntax_newer_than_the_supported_floor():
    result = subprocess.run(
        [*RUFF.command, "check", "--config", "ruff.toml", "--select", "E9", "--output-format", "concise", "."],
        cwd=REPO, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
