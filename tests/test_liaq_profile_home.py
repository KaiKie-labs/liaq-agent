"""``liaq`` must act on the profile it was asked for, inherited or selected."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _liaq(tmp_path, code, hermes_home=None, argv=("liaq",)):
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ}
    env.update(HOME=str(tmp_path), USERPROFILE=str(tmp_path), PYTHONPATH=str(REPO_ROOT))
    if hermes_home is not None:
        env["HERMES_HOME"] = str(hermes_home)
    return subprocess.run(
        [sys.executable, "-c", f"import sys; sys.argv = {list(argv)!r}\n{code}"],
        capture_output=True, text=True, env=env, cwd=tmp_path, check=False, timeout=120,
    )


def _profile(root, name):
    home = root / "profiles" / name
    home.mkdir(parents=True)
    (home / "config.yaml").write_text("{}\n")
    return home


def _resolved_home(tmp_path, **kwargs):
    result = _liaq(tmp_path, "import os, liaq_cli.main; print(os.environ['HERMES_HOME'])", **kwargs)
    assert result.returncode == 0, result.stderr
    return Path(result.stdout.strip().splitlines()[-1])


def test_inherited_liaq_profile_is_kept(tmp_path):
    work = _profile(tmp_path / ".liaq", "work")
    assert _resolved_home(tmp_path, hermes_home=work) == work


@pytest.mark.parametrize("foreign", [".hermes", ".hermes/profiles/work", ".liaq/profiles/work/nested"])
def test_other_inherited_homes_are_still_ignored(tmp_path, foreign):
    assert _resolved_home(tmp_path, hermes_home=tmp_path / foreign) == tmp_path / ".liaq"


def test_explicit_profile_beats_inherited_one(tmp_path):
    root = tmp_path / ".liaq"
    work, other = _profile(root, "work"), _profile(root, "other")
    assert _resolved_home(tmp_path, hermes_home=work, argv=("liaq", "-p", "other")) == other
    assert _resolved_home(tmp_path, hermes_home=work, argv=("liaq", "-p", "default")) == root


@pytest.mark.parametrize("argv,sticky", [
    (("liaq", "doctor"), "work"),
    (("liaq", "doctor", "-p", "work"), None),
    (("liaq", "-p", "work", "doctor"), None),
])
def test_doctor_checks_the_selected_profile(tmp_path, argv, sticky):
    work = _profile(tmp_path / ".liaq", "work")
    if sticky:
        (tmp_path / ".liaq" / "active_profile").write_text(sticky + "\n")
    # Stand in for the diagnostics themselves: only the routing is under test.
    code = (
        "import os, liaq_cli.doctor\n"
        "liaq_cli.doctor.run_doctor = lambda args: print('DOCTOR', os.environ['HERMES_HOME']) or 0\n"
        "import liaq_cli.main"
    )
    result = _liaq(tmp_path, code, argv=argv)
    assert result.returncode == 0, result.stderr
    assert f"DOCTOR {work}" in result.stdout, result.stdout + result.stderr
