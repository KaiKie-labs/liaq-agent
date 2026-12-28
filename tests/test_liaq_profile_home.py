"""``liaq`` must act on the profile it was asked for, inherited or selected."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _liaq(tmp_path, code, hermes_home=None, argv=("liaq",), extra_env=None):
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ}
    env.update(HOME=str(tmp_path), USERPROFILE=str(tmp_path), PYTHONPATH=str(REPO_ROOT))
    if hermes_home is not None:
        env["HERMES_HOME"] = str(hermes_home)
    env.update(extra_env or {})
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


PRINT = (
    "import os, liaq_cli.main; "
    "print(os.environ['HERMES_HOME']); print(os.environ.get('LIAQ_PROFILE_INSTANCE', ''))"
)


def _session(tmp_path, home):
    """The environment a running session in *home* hands to its children."""
    result = _liaq(tmp_path, PRINT, hermes_home=home)
    assert result.returncode == 0, result.stderr
    return {"LIAQ_PROFILE_INSTANCE": result.stdout.splitlines()[-1]}


def test_session_does_not_follow_a_recreated_profile(tmp_path):
    work = _profile(tmp_path / ".liaq", "work")
    session = _session(tmp_path, work)
    assert session["LIAQ_PROFILE_INSTANCE"]

    same = _liaq(tmp_path, PRINT, hermes_home=work, extra_env=session)
    assert same.returncode == 0, same.stderr
    assert str(work) in same.stdout.splitlines()

    shutil.rmtree(work)
    _profile(tmp_path / ".liaq", "work")
    stale = _liaq(tmp_path, PRINT, hermes_home=work, extra_env=session)
    assert stale.returncode != 0
    assert "deleted or replaced" in stale.stderr
    assert str(work) not in stale.stdout

    for name, home in (("work", work), ("default", tmp_path / ".liaq")):
        fresh = _liaq(tmp_path, PRINT, hermes_home=work, extra_env=session, argv=("liaq", "-p", name))
        assert fresh.returncode == 0, fresh.stderr
        assert str(home) in fresh.stdout.splitlines()


@pytest.mark.platforms("posix")
def test_dotdot_through_a_symlink_cannot_leave_the_liaq_home(tmp_path):
    root = tmp_path / ".liaq"
    (root / "profiles").mkdir(parents=True)
    foreign = tmp_path / "other" / "profiles"
    (foreign / "x").mkdir(parents=True)
    (foreign / "work").mkdir()
    (root / "profiles" / "link").symlink_to(foreign / "x")
    assert _resolved_home(tmp_path, hermes_home=f"{root}/profiles/link/../work") == root


@pytest.mark.platforms("posix")
def test_symlinked_profile_stays_selected(tmp_path):
    root = tmp_path / ".liaq"
    elsewhere = tmp_path / "disk" / "work"
    elsewhere.mkdir(parents=True)
    (elsewhere / "config.yaml").write_text("{}\n")
    (root / "profiles").mkdir(parents=True)
    (root / "profiles" / "work").symlink_to(elsewhere)
    assert _resolved_home(tmp_path, hermes_home=root / "profiles" / "work") == root / "profiles" / "work"


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_localappdata_never_gives_a_relative_home(tmp_path, value):
    home = _resolved_home(tmp_path, extra_env={"LOCALAPPDATA": value})
    assert home.is_absolute(), home
