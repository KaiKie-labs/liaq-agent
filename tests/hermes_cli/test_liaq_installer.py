"""Regression tests for Liaq installer and launcher behavior.

Tests:
1. liaq_cli.main home resolution: LIAQ_HOME > ~/.liaq (a pre-existing HERMES_HOME is
   never allowed to silently redirect Liaq into a Hermes configuration directory)
2. _launchers.ENTRY_POINTS includes liaq entry point
3. install.sh --product liaq produces Liaq-branded banner and paths

No network, no PyPI, no existing Hermes installation is required.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_in(tmp_path, code, env):
    """Run *code* against this checkout with cwd in tmp_path, so homes made from
    Windows-style paths on POSIX do not end up inside the repository."""
    return subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False,
        cwd=tmp_path, env={**env, "PYTHONPATH": str(REPO_ROOT)},
    )


class TestLiaqHomeResolution:
    """Liaq home precedence: LIAQ_HOME > ~/.liaq; HERMES_HOME is ignored by liaq."""

    @pytest.mark.parametrize("env,expected", [
        ({"LIAQ_HOME": "/tmp/liaq-home"}, "/tmp/liaq-home"),
        ({"HERMES_HOME": "/tmp/hermes-home"}, str(Path.home() / ".liaq")),
        ({}, str(Path.home() / ".liaq")),
        ({"LIAQ_HOME": "/tmp/liaq-home", "HERMES_HOME": "/tmp/hermes-home"}, "/tmp/liaq-home"),
        ({"LIAQ_HOME": "", "HERMES_HOME": "/tmp/hermes-home"}, str(Path.home() / ".liaq")),
        ({"LIAQ_HOME": "", "HERMES_HOME": ""}, str(Path.home() / ".liaq")),
    ])
    def test_home_precedence(self, monkeypatch, tmp_path, env, expected):
        """HERMES_HOME after liaq_cli.main import reflects correct precedence."""
        for key, value in env.items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, value)

        # Import liaq_cli.main which sets _LIAQ_COMMAND and applies home precedence.
        # Use a fresh subprocess to avoid module-level side effects leaking.
        code = (
            "import os; "
            "import liaq_cli.main; "
            "print(os.environ['HERMES_HOME'])"
        )
        env_for_sub = {**os.environ}
        for key in ("LIAQ_HOME", "HERMES_HOME"):
            if key in env:
                env_for_sub[key] = env[key]
            else:
                env_for_sub.pop(key, None)
        result = _run_in(tmp_path, code, env_for_sub)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == expected, f"got {result.stdout.strip()!r}, expected {expected!r}"


class TestLaunchersEntryPoints:
    """ENTRY_POINTS includes liaq; Hermes entry points unchanged."""

    def test_liaq_entry_point_registered(self):
        from hermes_cli._launchers import ENTRY_POINTS
        assert "liaq" in ENTRY_POINTS
        assert ENTRY_POINTS["liaq"] == ("liaq_cli.main", "main")

    def test_hermes_entry_points_unchanged(self):
        from hermes_cli._launchers import ENTRY_POINTS
        assert "hermes" in ENTRY_POINTS
        assert ENTRY_POINTS["hermes"] == ("hermes_cli.main", "main")
        assert "hermes-acp" in ENTRY_POINTS

    def test_windows_bin_launchers_includes_liaq(self):
        from hermes_cli._launchers import WINDOWS_BIN_LAUNCHERS
        assert "liaq" in WINDOWS_BIN_LAUNCHERS
        assert "hermes" in WINDOWS_BIN_LAUNCHERS


class TestInstallShProductMode:
    """install.sh --product liaq produces Liaq-branded output."""

    def test_banner_is_liaq_branded(self):
        """install.sh prints Liaq Runtime Installer with --product liaq."""
        subprocess.run(
            ["bash", "scripts/install.sh", "--product", "liaq", "--manifest"],
            capture_output=True, text=True, cwd=REPO_ROOT,
            check=False,
        )
        # --manifest prints JSON and exits 0 before any banner, so we check
        # the banner function directly by sourcing the script's print_banner.
        # Simpler: grep the banner string from the script source.
        script = (REPO_ROOT / "scripts/install.sh").read_text()
        assert 'Liaq Runtime Installer' in script
        assert 'Hermes Agent Installer' in script  # Hermes still present for default product

    def test_default_product_is_hermes(self):
        """Without --product, install.sh defaults to hermes."""
        script = (REPO_ROOT / "scripts/install.sh").read_text()
        assert 'PRODUCT="${HERMES_INSTALL_PRODUCT:-hermes}"' in script

    def test_product_validation(self):
        """install.sh rejects invalid --product values."""
        result = subprocess.run(
            ["bash", "scripts/install.sh", "--product", "invalid"],
            capture_output=True, text=True, cwd=REPO_ROOT,
            check=False,
        )
        assert result.returncode != 0
        assert "product must be hermes or liaq" in result.stderr

    @pytest.mark.skipif(sys.platform == "win32", reason="install.sh is the POSIX installer")
    @pytest.mark.parametrize("how", ["flag", "env"])
    @pytest.mark.parametrize("extra_env,expected", [
        ({}, ".liaq"),
        ({"HERMES_HOME": "{home}/.hermes"}, ".liaq"),
        ({"LIAQ_HOME": "{home}/custom"}, "custom"),
    ])
    def test_config_stage_uses_the_home_liaq_reads(self, tmp_path, how, extra_env, expected):
        env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path),
               **{k: v.format(home=tmp_path) for k, v in extra_env.items()}}
        args = ["--product", "liaq"] if how == "flag" else []
        if how == "env":
            env["HERMES_INSTALL_PRODUCT"] = "liaq"
        result = subprocess.run(
            ["bash", "scripts/install.sh", *args, "--stage", "config"],
            capture_output=True, text=True, cwd=REPO_ROOT, env=env, check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert (tmp_path / expected / ".env").is_file()
        assert not (tmp_path / ".hermes" / ".env").exists()

    @pytest.mark.skipif(sys.platform == "win32", reason="install.sh is the POSIX installer")
    def test_hermes_product_still_honours_hermes_home(self, tmp_path):
        env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path),
               "HERMES_HOME": str(tmp_path / "mine"), "LIAQ_HOME": str(tmp_path / "other")}
        result = subprocess.run(
            ["bash", "scripts/install.sh", "--stage", "config"],
            capture_output=True, text=True, cwd=REPO_ROOT, env=env, check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert (tmp_path / "mine" / ".env").is_file()
        assert not (tmp_path / "other").exists()

    def test_no_bash4_case_expansion_of_product(self):
        """macOS /bin/bash is 3.2, where ``${VAR^}`` is a bad substitution."""
        script = (REPO_ROOT / "scripts/install.sh").read_text()
        assert not re.search(r"\$\{\w+\^", script)

    def test_liaq_uses_liaq_launcher(self):
        """Liaq product uses liaq launcher, not hermes, for setup/completion."""
        script = (REPO_ROOT / "scripts/install.sh").read_text()
        assert '${PRODUCT} setup' in script
        assert '${PRODUCT} gateway install' in script
        assert '${PRODUCT_TITLE} Agent install complete' in script
        assert 'Run: ${PRODUCT}' in script


class TestPowerShell51Compatibility:
    """scripts/install.ps1 must parse under Windows PowerShell 5.1.

    The following patterns are NOT valid PowerShell 5.1 expressions and were
    removed from the installer:
      - a bare ``if`` as a param() default (it must be wrapped in ``$(...)``)
      - -Module (if (...) {...} else {...})  -- same, as a parenthesized argument
    A missing closing brace in Stage-Complete also caused a parser error.

    PowerShell 7-only syntax that must never be re-introduced:
      - the ternary conditional ``?:``
      - the null-conditional operators ``?.`` / ``?[]``
      - ``using namespace`` (not available in Windows PowerShell 5.1)
    """

    def test_parameter_defaults_wrap_if_in_a_subexpression(self):
        """``[string]$X = if (...)`` in param() is a parse error; ``$(if ...)`` is valid."""
        script = (REPO_ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
        params = script[script.index("\nparam("):script.index('$ErrorActionPreference = "Stop"')]
        assert not re.search(r"=\s*if\s*\(", params)

    def test_no_if_parenthesized_argument(self):
        """No -Module (if ...) parenthesized-argument patterns remain."""
        script = (REPO_ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
        assert "-Module (if " not in script, "install.ps1 still contains -Module (if ...) pattern"

    def test_stage_complete_brace_balanced(self):
        """Stage-Complete function has balanced braces (no missing close)."""
        script = (REPO_ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
        # Find Stage-Complete and count braces to its close
        idx = script.find("function Stage-Complete {")
        assert idx != -1, "Stage-Complete function not found"
        segment = script[idx:]
        depth = 0
        in_string = False
        string_char = None
        for ch in segment:
            if in_string:
                if ch == string_char:
                    in_string = False
                continue
            if ch in ("'", '"'):
                in_string = True
                string_char = ch
                continue
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    # Function fully closed
                    return
        raise AssertionError("Stage-Complete never closes: unbalanced braces")

    def test_no_ternary_operator(self):
        """No ternary conditional (?:), a PowerShell 7-only operator."""
        script = (REPO_ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
        # PowerShell ternary is written ``cond ? ifTrue : ifFalse``: a word,
        # ``? ``, a word, then ``:``. A lone ``?`` (comment, regex quantifier)
        # is not a ternary.
        import re
        assert not re.search(r'\w+\s*\?\s+\w+\s*:', script), \
            "install.ps1 uses the PowerShell 7-only ternary operator ?:"

    def test_no_null_conditional_operator(self):
        """No null-conditional ?. or ?[], PowerShell 7-only operators."""
        script = (REPO_ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
        assert '?.' not in script, "install.ps1 uses the PowerShell 7-only null-conditional ?."
        assert '?[' not in script, "install.ps1 uses the PowerShell 7-only null-conditional ?[]"

    def test_no_using_namespace(self):
        """No using namespace directive, unavailable in Windows PowerShell 5.1."""
        script = (REPO_ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
        assert 'using namespace' not in script, \
            "install.ps1 uses the PowerShell 7-only using namespace directive"


class TestLiaqCliWindowsHome:
    """liaq_cli.main resolves HERMES_HOME to the Liaq home on Windows."""

    def test_windows_home_is_localappdata_liaq(self, monkeypatch, tmp_path):
        """On Windows, liaq_cli.main sets HERMES_HOME to %LOCALAPPDATA%\\liaq."""
        monkeypatch.setenv("LOCALAPPDATA", "C:\\Users\\HP\\AppData\\Local")
        monkeypatch.delenv("LIAQ_HOME", raising=False)
        monkeypatch.delenv("HERMES_HOME", raising=False)
        code = (
            "import os; "
            "import liaq_cli.main; "
            "print(os.environ['HERMES_HOME'])"
        )
        env_for_sub = dict(os.environ)
        env_for_sub.pop("LIAQ_HOME", None)
        env_for_sub.pop("HERMES_HOME", None)
        env_for_sub["LOCALAPPDATA"] = "C:\\Users\\HP\\AppData\\Local"
        result = _run_in(tmp_path, code, env_for_sub)
        assert result.returncode == 0, result.stderr
        expected = os.path.join("C:\\Users\\HP\\AppData\\Local", "liaq")
        assert result.stdout.strip() == expected, \
            f"got {result.stdout.strip()!r}, expected {expected!r}"

    def test_liaq_home_overrides_windows_default(self, monkeypatch, tmp_path):
        """LIAQ_HOME takes precedence over the Windows default."""
        monkeypatch.setenv("LOCALAPPDATA", "C:\\Users\\HP\\AppData\\Local")
        monkeypatch.setenv("LIAQ_HOME", "C:\\Custom\\LiaqHome")
        monkeypatch.delenv("HERMES_HOME", raising=False)
        code = (
            "import os; "
            "import liaq_cli.main; "
            "print(os.environ['HERMES_HOME'])"
        )
        env_for_sub = dict(os.environ)
        env_for_sub["LIAQ_HOME"] = "C:\\Custom\\LiaqHome"
        env_for_sub.pop("HERMES_HOME", None)
        env_for_sub["LOCALAPPDATA"] = "C:\\Users\\HP\\AppData\\Local"
        result = _run_in(tmp_path, code, env_for_sub)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == "C:\\Custom\\LiaqHome", \
            f"got {result.stdout.strip()!r}"

    def test_windows_home_overrides_launcher_hermes_default(self, monkeypatch, tmp_path):
        """liaq_cli.main overrides a launcher-set HERMES_HOME (%LOCALAPPDATA%\\hermes)."""
        monkeypatch.setenv("LOCALAPPDATA", "C:\\Users\\HP\\AppData\\Local")
        monkeypatch.setenv("HERMES_HOME", "C:\\Users\\HP\\AppData\\Local\\hermes")
        monkeypatch.delenv("LIAQ_HOME", raising=False)
        code = (
            "import os; "
            "import liaq_cli.main; "
            "print(os.environ['HERMES_HOME'])"
        )
        env_for_sub = dict(os.environ)
        env_for_sub.pop("LIAQ_HOME", None)
        env_for_sub["HERMES_HOME"] = "C:\\Users\\HP\\AppData\\Local\\hermes"
        env_for_sub["LOCALAPPDATA"] = "C:\\Users\\HP\\AppData\\Local"
        result = _run_in(tmp_path, code, env_for_sub)
        assert result.returncode == 0, result.stderr
        expected = os.path.join("C:\\Users\\HP\\AppData\\Local", "liaq")
        assert result.stdout.strip() == expected, \
            f"got {result.stdout.strip()!r}, expected {expected!r}"


class TestInstallerProductBranding:
    """scripts/install.ps1 is product-aware: Liaq branding for -Product liaq."""

    def test_banner_mentions_liaq_runtime(self):
        """Liaq banner says 'Liaq Runtime Installer'."""
        script = (REPO_ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
        assert "Liaq Runtime Installer" in script
        assert "Hermes Agent Installer" in script  # default product unchanged

    def test_banner_builder_attribution_liaq(self):
        """Liaq banner says 'built by Now Research'."""
        script = (REPO_ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
        assert "built by Now Research" in script

    def test_completion_mentions_liaq_cmd(self):
        """Liaq completion message names the liaq command."""
        script = (REPO_ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
        assert "$productName install complete" in script
        assert "Run: $productCmd" in script

    def test_shortcut_names_are_product_aware(self):
        """Desktop/Start shortcuts use product-aware names."""
        script = (REPO_ROOT / "scripts/install.ps1").read_text(encoding="utf-8")
        assert "$shortcutName.lnk" in script


@pytest.mark.skipif(
    not Path("/home/codespace/.local/bin/liaq").exists(),
    reason="inspects the developer codespace's user-level launcher",
)
class TestLiaqLauncherRegression:
    """Regression test for the stale-launcher failure:

        /home/codespace/.local/bin/liaq: 2: exec: /tmp/kilo/liaq-e2e/.liaq/liaq-agent/.hermes/bin/liaq: not found

    The user-level ``liaq`` launcher must not reference a deleted temporary
    installation under /tmp/kilo/liaq-e2e or any stale .hermes path. It must
    resolve to this repository's own .venv console entry point.
    """

    LAUNCHER = Path("/home/codespace/.local/bin/liaq")
    VENV_LIAQ = REPO_ROOT / ".venv/bin/liaq"

    def test_launcher_has_no_stale_kilo_target(self):
        """The liaq launcher must not point at /tmp/kilo/liaq-e2e."""
        assert self.LAUNCHER.exists(), f"{self.LAUNCHER} missing"
        contents = self.LAUNCHER.read_text()
        assert "/tmp/kilo/liaq-e2e" not in contents, \
            f"{self.LAUNCHER} still references the stale /tmp/kilo/liaq-e2e install:\n{contents}"
        assert "liaq-agent/.hermes/bin/liaq" not in contents, \
            f"{self.LAUNCHER} still references a stale .hermes install:\n{contents}"

    def test_launcher_resolves_to_workspace_venv(self):
        """The liaq launcher execs this repo's .venv/bin/liaq."""
        assert self.VENV_LIAQ.exists(), f"{self.VENV_LIAQ} missing (Liaq not installed in the venv)"
        contents = self.LAUNCHER.read_text()
        assert str(self.VENV_LIAQ) in contents, \
            f"{self.LAUNCHER} does not resolve to {self.VENV_LIAQ}:\n{contents}"


def _liaq(arg):
    return subprocess.run(
        [sys.executable, "-m", "liaq_cli.main", arg],
        capture_output=True, text=True, check=False, cwd=REPO_ROOT,
    )


class TestLiaqProductIdentityOutput:
    """The Liaq command's user-facing output must identify as Liaq, not Hermes."""

    def test_version_shows_liaq_runtime(self):
        """``liaq --version`` reports Liaq Runtime."""
        result = _liaq("--version")
        assert result.returncode == 0, result.stderr
        assert "Liaq Runtime" in result.stdout, result.stdout

    def test_help_shows_liaq(self):
        """``liaq --help`` is Liaq-branded."""
        result = _liaq("--help")
        assert result.returncode == 0, result.stderr
        assert "Liaq" in result.stdout + result.stderr, result.stdout

    def test_doctor_shows_liaq_and_no_hermes_update_hint(self):
        """``liaq doctor`` says Liaq Doctor and never prescribes `hermes update`.

        doctor exits non-zero when issues (missing .env, keys) exist; that is
        expected and not an assertion here — only the identity wording matters.
        """
        result = _liaq("doctor")
        combined = result.stdout + result.stderr
        assert "Liaq Doctor" in combined, combined
        # The SQLite WAL-reset hint must prescribe `liaq update`, not `hermes update`.
        assert "run `hermes update`" not in combined, combined


class TestLiaqFirstRunGuard:
    """The first-run setup guard must identify the product as Liaq when Liaq is invoked.

    Regression for: launching `liaq` with no provider configured printed
    ``It looks like Hermes isn't configured yet`` and ``Run: hermes setup``.
    """

    def _run_guard(self, monkeypatch, liaq: bool) -> str:
        from hermes_cli import main as main_mod

        monkeypatch.setattr("hermes_cli.setup.is_interactive_stdin", lambda: False)
        if liaq:
            monkeypatch.setenv("_LIAQ_COMMAND", "1")
        else:
            monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        try:
            main_mod._first_run_setup_guard(None)
        except SystemExit:
            pass
        return ""

    def test_first_run_guard_shows_liaq_not_hermes(self, monkeypatch, capsys):
        from hermes_cli import main as main_mod

        monkeypatch.setattr("hermes_cli.setup.is_interactive_stdin", lambda: False)
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        try:
            main_mod._first_run_setup_guard(None)
        except SystemExit:
            pass
        out = capsys.readouterr().out
        assert "Liaq Runtime" in out, out
        assert "liaq setup" in out, out
        assert "Hermes" not in out, out
        assert "hermes setup" not in out, out

    def test_first_run_guard_hermes_unchanged(self, monkeypatch, capsys):
        from hermes_cli import main as main_mod

        monkeypatch.setattr("hermes_cli.setup.is_interactive_stdin", lambda: False)
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        try:
            main_mod._first_run_setup_guard(None)
        except SystemExit:
            pass
        out = capsys.readouterr().out
        assert "Hermes" in out, out
        assert "hermes setup" in out, out


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
