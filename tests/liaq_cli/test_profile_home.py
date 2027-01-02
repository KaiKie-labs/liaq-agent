"""``liaq`` must act on the profile it was asked for, inherited or selected."""

import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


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
    # Stub the diagnostics as liaq imports them, not before: doctor snapshots its home at import.
    code = (
        "import builtins, sys\n"
        "real = builtins.__import__\n"
        "def hook(name, *args, **kwargs):\n"
        "    module = real(name, *args, **kwargs)\n"
        "    if name == 'liaq_cli.doctor':\n"
        "        doctor = sys.modules[name]\n"
        "        doctor.run_doctor = lambda args: print('DOCTOR', doctor.HERMES_HOME) or 0\n"
        "    return module\n"
        "builtins.__import__ = hook\n"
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


@pytest.mark.platforms("posix")
def test_a_liaq_home_spelled_with_variables_still_binds_the_profile(tmp_path):
    work = _profile(tmp_path / ".liaq", "work")
    result = _liaq(tmp_path, PRINT, argv=("liaq", "-p", "work"), extra_env={"LIAQ_HOME": "$HOME/.liaq"})
    assert result.returncode == 0, result.stderr
    home, token = result.stdout.splitlines()[-2:]
    assert Path(home) == work and token.endswith(f"|{work}"), result.stdout


@pytest.mark.parametrize("command", [("status",), ("pm", "--help")])
def test_a_stale_session_stops_before_any_command_runs(tmp_path, command):
    work = _profile(tmp_path / ".liaq", "work")
    session = _session(tmp_path, work)
    shutil.rmtree(work)
    _profile(tmp_path / ".liaq", "work")
    result = _liaq(tmp_path, "import liaq_cli.main", hermes_home=work, extra_env=session,
                   argv=("liaq", *command))
    assert result.returncode != 0 and "deleted or replaced" in result.stderr, result.stdout + result.stderr


def test_a_tombstoned_profile_counts_as_deleted(tmp_path):
    """``profile delete`` can leave the directory, id included, when files are still held open."""
    work = _profile(tmp_path / ".liaq", "work")
    session = _session(tmp_path, work)
    (work.parent / ".deleted").mkdir()
    (work.parent / ".deleted" / "work").write_text("")
    result = _liaq(tmp_path, PRINT, hermes_home=work, extra_env=session)
    assert result.returncode != 0 and "deleted or replaced" in result.stderr, result.stderr


def test_an_incomplete_instance_id_is_replaced(tmp_path):
    work = _profile(tmp_path / ".liaq", "work")
    (work / ".instance-id").write_text("")
    session = _session(tmp_path, work)
    published = (work / ".instance-id").read_text()
    assert published and session["LIAQ_PROFILE_INSTANCE"] == f"{published}|{work}"
    assert [path.name for path in work.glob(".instance-id*")] == [".instance-id"]


def test_copies_of_a_profile_do_not_inherit_its_instance_id(tmp_path, monkeypatch):
    from hermes_cli import profiles

    root = tmp_path / ".liaq"
    work = _profile(root, "work")
    (work / ".instance-id").write_text("source-id")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HERMES_HOME", str(root))

    clone = profiles.create_profile("copy", clone_from="work", clone_all=True, no_alias=True)
    assert not (clone / ".instance-id").exists()
    archive = profiles.export_profile("work", str(tmp_path / "work"))
    with tarfile.open(archive) as tar:
        assert not [name for name in tar.getnames() if name.endswith(".instance-id")]
    # An archive made by an older build still carries the id.
    with tarfile.open(tmp_path / "old.tar.gz", "w:gz") as tar:
        tar.add(work, arcname="old")
    assert not (profiles.import_profile(str(tmp_path / "old.tar.gz")) / ".instance-id").exists()


@pytest.mark.platforms("posix")
def test_an_inherited_profile_spelled_with_variables_is_not_stale(tmp_path):
    work = _profile(tmp_path / ".liaq", "work")
    session = _session(tmp_path, work)
    session["LIAQ_PROFILE_INSTANCE"] = session["LIAQ_PROFILE_INSTANCE"].split("|")[0] + f"|{work}"
    result = _liaq(tmp_path, PRINT, hermes_home="$HOME/.liaq/profiles/work", extra_env=session)
    assert result.returncode == 0, result.stderr
    home, token = result.stdout.splitlines()[-2:]
    assert Path(home) == work, result.stdout
    assert token.split("|")[0] == session["LIAQ_PROFILE_INSTANCE"].split("|")[0]


def test_a_profile_recreated_during_startup_is_not_adopted(tmp_path):
    work = _profile(tmp_path / ".liaq", "work")
    session = _session(tmp_path, work)
    code = (
        "import builtins, shutil\n"
        "from pathlib import Path\n"
        "real = builtins.__import__\n"
        "def hook(name, *args, **kwargs):\n"
        "    module = real(name, *args, **kwargs)\n"
        "    if name == 'hermes_cli.main':\n"
        "        builtins.__import__ = real\n"
        f"        shutil.rmtree({str(work)!r}); Path({str(work)!r}).mkdir()\n"
        "    return module\n"
        "builtins.__import__ = hook\n"
        "import liaq_cli.main"
    )
    result = _liaq(tmp_path, code, hermes_home=work, extra_env=session)
    assert result.returncode != 0 and "deleted or replaced" in result.stderr, result.stderr
