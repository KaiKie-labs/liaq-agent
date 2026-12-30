"""install.ps1 -Product liaq must leave the caller's shell and Hermes install alone."""
from pathlib import Path
import json
import shutil
import subprocess
import uuid

import pytest

ROOT = Path(__file__).resolve().parents[2]
INSTALLER = ROOT / "scripts" / "install.ps1"

pytestmark = pytest.mark.platforms("windows")


def _powershell(tmp_path, monkeypatch, script):
    powershell = shutil.which("powershell")
    if not powershell:
        pytest.skip("Windows PowerShell is required")
    for name in ("HERMES_HOME", "LIAQ_HOME", "HERMES_REPO_URL", "HERMES_INSTALL_PRODUCT"):
        monkeypatch.delenv(name, raising=False)
    wrapper = tmp_path / "run.ps1"
    wrapper.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(wrapper)],
        check=False, capture_output=True, text=True, encoding="utf-8", errors="replace",
        stdin=subprocess.DEVNULL, timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout.splitlines()


@pytest.mark.parametrize("arguments,code", [("-Manifest", 0), ("-Stage bogus", 2)])
@pytest.mark.parametrize("before", ["C:\\caller\\hermes", None])
def test_liaq_run_restores_the_callers_hermes_home(tmp_path, monkeypatch, arguments, code, before):
    setup = f"$env:HERMES_HOME = '{before}'\n" if before else ""
    lines = _powershell(tmp_path, monkeypatch, (
        f"{setup}$env:LIAQ_HOME = '{tmp_path / 'liaq'}'\n"
        f"& '{INSTALLER}' -Product liaq {arguments}\n"
        "Write-Output \"code=$LASTEXITCODE\"\n"
        "Write-Output \"home=[$env:HERMES_HOME]\"\n"
    ))
    assert f"code={code}" in lines, lines
    assert f"home=[{before or ''}]" in lines, lines


@pytest.mark.parametrize("product,expected", [("liaq", "C:\\a;C:\\new"), ("hermes", "C:\\new;C:\\a")])
def test_liaq_launchers_go_behind_existing_path_entries(tmp_path, monkeypatch, product, expected):
    append = "$true" if product == "liaq" else "$false"
    lines = _powershell(tmp_path, monkeypatch, (
        f". '{INSTALLER}' -Product {product}\n"
        f"Write-Output (Join-PathEntry 'C:\\a' 'C:\\new' {append})\n"
    ))
    assert expected in lines, lines


@pytest.mark.parametrize("product,slug", [
    ("liaq", "KaiKie-labs/liaq-agent"), ("hermes", "NousResearch/hermes-agent"),
])
def test_each_product_installs_from_its_own_repository(tmp_path, monkeypatch, product, slug):
    lines = _powershell(tmp_path, monkeypatch, (
        f". '{INSTALLER}' -Product {product}\n"
        "Write-Output \"url=$RepoUrl\"\n"
    ))
    assert f"url=https://github.com/{slug}.git" in lines, lines


def test_blank_liaq_home_uses_the_default(tmp_path, monkeypatch):
    local = tmp_path / "AppData"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    lines = _powershell(tmp_path, monkeypatch, (
        "$env:LIAQ_HOME = '   '\n"
        f"& '{INSTALLER}' -Product liaq -ShowResolvedPaths\n"
    ))
    report = json.loads("\n".join(lines))
    assert Path(report["hermes_home"]) == local / "liaq", report


@pytest.mark.parametrize("value", ["", "   "])
def test_a_blank_localappdata_gives_the_home_liaq_reads(tmp_path, monkeypatch, value):
    lines = _powershell(tmp_path, monkeypatch, (
        f". '{INSTALLER}' -Product liaq\n"
        f"$env:USERPROFILE = '{tmp_path}'\n"
        f"$env:LOCALAPPDATA = '{value}'\n"
        "Write-Output \"home=$(Get-LiaqDefaultHome)\"\n"
    ))
    assert f"home={tmp_path / 'AppData' / 'Local' / 'liaq'}" in lines, lines


@pytest.mark.parametrize("before", ["C:\\new;C:\\a", "C:\\NEW\\;C:\\a;C:\\new", "C:\\a"])
def test_an_earlier_liaq_entry_moves_behind_the_others(tmp_path, monkeypatch, before):
    lines = _powershell(tmp_path, monkeypatch, (
        f". '{INSTALLER}' -Product liaq\n"
        f"Write-Output (Move-PathEntryLast '{before}' 'C:\\new')\n"
    ))
    assert "C:\\a;C:\\new" in lines, lines


# The tests below write a real registry value, under a throwaway key instead of
# HKCU\Environment, and read it back with winreg, which never expands.
_BIN = r"C:\Users\liaq test\AppData\Local\liaq\bin"
_BIN_AS_STORED = r"%LIAQ_TEST_LOCAL%\liaq\bin"
_OTHERS = [
    r"%LOCALAPPDATA%\Microsoft\WindowsApps",
    r"C:\Program Files\Git\cmd",
    r"%USERPROFILE%\.cargo\bin",
    r"%NOT_DEFINED_ANYWHERE%\tools",
    "",
    "C:\\trailing\\",
]


@pytest.fixture
def scratch_key():
    import winreg

    name = rf"Software\LiaqInstallerTests\{uuid.uuid4().hex}"
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, name).Close()
    yield name
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, name)


def _store(name, entries, kind):
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, name, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "Path", 0, kind, ";".join(entries))


def _stored(name):
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, name) as key:
        value, kind = winreg.QueryValueEx(key, "Path")
    return value.split(";"), kind


def _publish(tmp_path, monkeypatch, key, process_path=(), times=1):
    """Run the installer's real PATH step; return (process PATH, change broadcasts)."""
    monkeypatch.setenv("LIAQ_TEST_LOCAL", r"C:\Users\liaq test\AppData\Local")
    lines = _powershell(tmp_path, monkeypatch, (
        f". '{INSTALLER}' -Product liaq\n"
        f"function Get-UserEnvironmentKey {{ '{key}' }}\n"
        "function Send-EnvironmentChange { Write-Host 'broadcast' }\n"
        f"$env:Path = '{';'.join(process_path)}'\n"
        + f"Set-LauncherUserPath '{_BIN}'\n" * times
        + "Write-Output \"process=$env:Path\"\n"
    ))
    process = next(line for line in lines if line.startswith("process="))
    return process.removeprefix("process=").split(";"), lines.count("broadcast")


@pytest.mark.parametrize("before,kept", [
    ([_BIN, *_OTHERS], _BIN),
    ([*_OTHERS[:2], _BIN, *_OTHERS[2:]], _BIN),
    ([*_OTHERS, _BIN], _BIN),
    ([_BIN + "\\", *_OTHERS, _BIN.upper(), _BIN], _BIN),
    ([_BIN_AS_STORED, *_OTHERS, _BIN], _BIN_AS_STORED),
    (list(_OTHERS), _BIN),
], ids=["first", "middle", "last", "duplicates", "variable-spelling", "absent"])
def test_stored_user_path_keeps_other_entries_as_written(tmp_path, monkeypatch, scratch_key, before, kept):
    import winreg

    _store(scratch_key, before, winreg.REG_EXPAND_SZ)
    _publish(tmp_path, monkeypatch, scratch_key)
    assert _stored(scratch_key) == ([*_OTHERS, kept], winreg.REG_EXPAND_SZ)


def test_upgrade_writes_once_and_keeps_the_value_type(tmp_path, monkeypatch, scratch_key):
    import winreg

    _store(scratch_key, [_BIN, r"C:\a"], winreg.REG_SZ)
    _, broadcasts = _publish(tmp_path, monkeypatch, scratch_key, times=2)
    assert _stored(scratch_key) == ([r"C:\a", _BIN], winreg.REG_SZ)
    assert broadcasts == 1


def test_first_install_without_a_user_path_creates_an_expandable_one(tmp_path, monkeypatch, scratch_key):
    import winreg

    _publish(tmp_path, monkeypatch, scratch_key)
    assert _stored(scratch_key) == ([_BIN], winreg.REG_EXPAND_SZ)


def test_process_path_moves_the_liaq_entry_last(tmp_path, monkeypatch, scratch_key):
    process, _ = _publish(tmp_path, monkeypatch, scratch_key,
                          process_path=[_BIN, r"C:\a", _BIN + "\\", r"C:\b"])
    assert process == [r"C:\a", r"C:\b", _BIN]
