"""Regression tests for Liaq installer and launcher behavior.

Tests:
1. liaq_cli.main home resolution: LIAQ_HOME > ~/.liaq (a pre-existing HERMES_HOME is
   never allowed to silently redirect Liaq into a Hermes configuration directory)
2. _launchers.ENTRY_POINTS includes liaq entry point
3. install.sh --product liaq produces Liaq-branded banner and paths

No network, no PyPI, no existing Hermes installation is required.
"""

import os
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

    @pytest.mark.platforms("posix")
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

    @pytest.mark.platforms("posix")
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

    def test_liaq_uses_liaq_launcher(self):
        """Liaq product uses liaq launcher, not hermes, for setup/completion."""
        script = (REPO_ROOT / "scripts/install.sh").read_text()
        assert '${PRODUCT} setup' in script
        assert '${PRODUCT} gateway install' in script
        assert '${PRODUCT_TITLE} Agent install complete' in script
        assert 'Run: ${PRODUCT}' in script


# /bin/bash on macOS is 3.2, the oldest shell the installer has to run under.
BASH = "/bin/bash"


def _install_sh(home, *args, extra_env=None, path=None):
    env = {"PATH": path or os.environ["PATH"], "HOME": str(home), **(extra_env or {})}
    return subprocess.run(
        [BASH, "scripts/install.sh", *args],
        capture_output=True, text=True, cwd=REPO_ROOT, env=env, check=False, timeout=120,
    )


@pytest.mark.platforms("posix")
class TestInstallShExecution:
    """Behaviour of install.sh, run for real against throwaway homes."""

    @pytest.mark.parametrize("product,shown,absent", [
        ("liaq", ("Liaq Installer", "by KaiKie"), ("Nous Research", "Now Research")),
        ("hermes", ("Hermes Agent Installer", "by Nous Research"), ("Liaq", "KaiKie")),
    ])
    def test_banner(self, tmp_path, product, shown, absent):
        result = subprocess.run(
            [BASH, "-c", f". scripts/install.sh --product {product} --manifest >/dev/null; print_banner"],
            capture_output=True, text=True, cwd=REPO_ROOT, check=False,
            env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)},
        )
        assert result.returncode == 0, result.stderr
        for text in shown:
            assert text in result.stdout
        for text in absent:
            assert text not in result.stdout

    @pytest.mark.parametrize("value,expected", [("  {home}/custom  ", "custom"), ("   ", ".liaq")])
    def test_liaq_home_is_trimmed(self, tmp_path, value, expected):
        result = _install_sh(tmp_path, "--product", "liaq", "--stage", "config",
                             extra_env={"LIAQ_HOME": value.format(home=tmp_path)})
        assert result.returncode == 0, result.stdout + result.stderr
        assert (tmp_path / expected / ".env").is_file()

    @pytest.mark.parametrize("value", ["relative", "~/relative", "$HOME/relative", "${HOME}/relative"])
    def test_liaq_home_is_made_absolute(self, value):
        home = "/home/someone"
        result = subprocess.run(
            [BASH, "-c", '. scripts/install.sh --product liaq --manifest >/dev/null; printf %s "$INSTALL_DIR"'],
            capture_output=True, text=True, cwd=REPO_ROOT, check=False,
            env={"PATH": os.environ["PATH"], "HOME": home, "LIAQ_HOME": value},
        )
        base = str(REPO_ROOT) if value == "relative" else home
        assert result.stdout == f"{base}/relative/liaq-agent", result.stdout + result.stderr

    @pytest.mark.parametrize("active", [True, False])
    def test_earlier_checkout_notice_skips_the_active_home(self, tmp_path, active):
        (tmp_path / ".hermes" / "liaq-agent").mkdir(parents=True)
        extra = {"LIAQ_HOME": str(tmp_path / ".hermes")} if active else {}
        result = _install_sh(tmp_path, "--product", "liaq", "--stage", "config", extra_env=extra)
        assert result.returncode == 0, result.stdout + result.stderr
        assert ("earlier Liaq checkout" in result.stdout + result.stderr) is not active

    @pytest.mark.parametrize("product,identity,ok", [
        ("liaq", "Liaq Runtime", True),
        ("liaq", "Hermes Agent", False),
        ("hermes", "Hermes Agent", True),
        ("hermes", "Liaq Runtime", False),
        ("liaq", "Something Else", False),
    ])
    def test_complete_stage_checks_each_products_identity(self, tmp_path, product, identity, ok):
        checkout = tmp_path / "checkout"
        launcher = checkout / ".hermes" / "bin" / product
        launcher.parent.mkdir(parents=True)
        launcher.write_text(f"#!/bin/sh\necho '{identity} v1.0'\n")
        launcher.chmod(0o755)
        result = _install_sh(tmp_path, "--product", product, "--dir", str(checkout), "--stage", "complete")
        assert (result.returncode == 0) is ok, result.stdout + result.stderr

    def test_complete_stage_without_the_products_stage(self, tmp_path):
        """A stage-driven run may skip `products`; there is no launcher to check."""
        checkout = tmp_path / "checkout"
        checkout.mkdir()
        result = _install_sh(tmp_path, "--dir", str(checkout), "--stage", "complete")
        assert result.returncode == 0, result.stdout + result.stderr

    def test_complete_stage_rejects_a_launcher_that_cannot_run(self, tmp_path):
        launcher = tmp_path / "checkout" / ".hermes" / "bin" / "liaq"
        launcher.parent.mkdir(parents=True)
        launcher.write_text("#!/bin/sh\necho 'Liaq Runtime v1.0'\n")
        launcher.chmod(0o644)
        result = _install_sh(tmp_path, "--product", "liaq", "--dir", str(tmp_path / "checkout"),
                             "--stage", "complete")
        assert result.returncode != 0, result.stdout + result.stderr

    @pytest.mark.parametrize("ours", [True, False])
    def test_warns_when_the_command_starts_another_checkout(self, tmp_path, ours):
        checkout = tmp_path / "checkout"
        launcher = checkout / ".hermes" / "bin" / "liaq"
        launcher.parent.mkdir(parents=True)
        launcher.write_text("#!/bin/sh\necho 'Liaq Runtime v1.0'\n")
        launcher.chmod(0o755)
        command = tmp_path / ".local" / "bin" / "liaq"
        command.parent.mkdir(parents=True)
        target = launcher if ours else tmp_path / "old" / ".hermes" / "bin" / "liaq"
        command.write_text(f'#!/bin/sh\nexec {target} "$@"\n')
        result = _install_sh(tmp_path, "--product", "liaq", "--dir", str(checkout), "--stage", "complete")
        assert result.returncode == 0, result.stdout + result.stderr
        assert ("does not start this install" in result.stdout + result.stderr) is not ours
        # A link into a deleted checkout starts nothing: that needs saying too.
        command.unlink()
        command.symlink_to(tmp_path / "deleted" / "liaq")
        result = _install_sh(tmp_path, "--product", "liaq", "--dir", str(checkout), "--stage", "complete")
        assert "does not start this install" in result.stdout + result.stderr

    def test_full_run_requires_the_launcher(self, tmp_path):
        checkout = tmp_path / "checkout"
        checkout.mkdir()
        result = subprocess.run(
            [BASH, "-c", '. scripts/install.sh --manifest >/dev/null; INSTALL_DIR="$0"; '
                         "INSTALL_LADDER=true; stage_complete", str(checkout)],
            capture_output=True, text=True, cwd=REPO_ROOT, check=False,
            env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)},
        )
        assert result.returncode != 0
        assert "executable not found" in result.stdout + result.stderr


_LIAQ_URL = "https://github.com/KaiKie-labs/liaq-agent.git"
_HERMES_URL = "https://github.com/NousResearch/hermes-agent.git"


def _git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def offline_github(tmp_path):
    """A HOME whose git reads both products' GitHub URLs from local repositories."""
    home = tmp_path / "home"
    home.mkdir()
    config = []
    for name, url in (("liaq", _LIAQ_URL), ("hermes", _HERMES_URL)):
        repo = tmp_path / f"{name}-origin"
        repo.mkdir()
        _git("init", "-q", "-b", "main", cwd=repo)
        (repo / "PRODUCT").write_text(name)
        _git("add", "PRODUCT", cwd=repo)
        _git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", name, cwd=repo)
        config.append(f'[url "{repo.as_uri()}"]\n\tinsteadOf = {url}\n')
    (home / ".gitconfig").write_text("".join(config))
    return home


@pytest.mark.platforms("posix")
class TestInstallShRepository:
    """Which repository each product is cloned and released from."""

    @pytest.mark.parametrize("product,url", [("liaq", _LIAQ_URL), ("hermes", _HERMES_URL)])
    def test_fresh_install_clones_the_products_repository(self, offline_github, product, url):
        checkout = offline_github / "checkout"
        result = _install_sh(offline_github, "--product", product, "--dir", str(checkout),
                             "--channel", "main", "--stage", "repository")
        assert result.returncode == 0, result.stdout + result.stderr
        assert (checkout / "PRODUCT").read_text() == product
        origin = subprocess.run(["git", "-C", str(checkout), "config", "--get", "remote.origin.url"],
                                capture_output=True, text=True, check=True).stdout.strip()
        assert origin == url

    def test_liaq_rerun_leaves_upstream_behind(self, offline_github):
        checkout = offline_github / "checkout"
        _git("clone", "-q", str(offline_github.parent / "hermes-origin"), str(checkout), cwd=offline_github)
        _git("remote", "set-url", "origin", _HERMES_URL, cwd=checkout)
        result = _install_sh(offline_github, "--product", "liaq", "--dir", str(checkout),
                             "--channel", "main", "--stage", "repository")
        assert result.returncode == 0, result.stdout + result.stderr
        assert (checkout / "PRODUCT").read_text() == "liaq"
        origin = subprocess.run(["git", "-C", str(checkout), "config", "--get", "remote.origin.url"],
                                capture_output=True, text=True, check=True).stdout.strip()
        assert origin == _LIAQ_URL, result.stdout + result.stderr

    @pytest.mark.parametrize("product,slug", [
        ("liaq", "KaiKie-labs/liaq-agent"), ("hermes", "NousResearch/hermes-agent"),
    ])
    def test_release_lookup_asks_the_products_repository(self, offline_github, product, slug):
        bin_dir = offline_github / "bin"
        bin_dir.mkdir()
        log = offline_github / "curl.log"
        curl = bin_dir / "curl"
        curl.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\nexit 22\n')
        curl.chmod(0o755)
        _install_sh(offline_github, "--product", product, "--dir", str(offline_github / "checkout"),
                    "--channel", "stable", "--stage", "repository",
                    path=f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        asked = log.read_text()
        assert f"https://api.github.com/repos/{slug}/releases/latest" in asked
        other = "NousResearch/" if product == "liaq" else "KaiKie-labs/"
        assert other not in asked


class TestLiaqUpdateSource:
    """`liaq update` must never pull Hermes into a Liaq checkout."""

    def test_releases_come_from_liaq_without_a_checkout_origin(self, monkeypatch):
        from hermes_cli.source_releases import source_repository

        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert source_repository() == "KaiKie-labs/liaq-agent"
        monkeypatch.delenv("_LIAQ_COMMAND")
        assert source_repository() == "NousResearch/hermes-agent"

    def test_passive_check_of_a_mirror_asks_the_products_repository(self, monkeypatch, tmp_path):
        from hermes_cli import source_check

        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        asked = []

        def resolve(channel, *args, repository=None, **kwargs):
            asked.append(repository)
            raise OSError("offline")

        monkeypatch.setattr(source_check, "resolve_source_target", resolve)
        mirror = source_check._Checkout(tmp_path, "git", None, "a" * 40, "main",
                                        "https://mirror.invalid/x.git", None, False)
        source_check._resolve_channel({}, "stable", mirror)
        from hermes_cli import update_downgrade_guard

        monkeypatch.setattr(update_downgrade_guard, "would_refuse",
                            lambda root, target, home, *, remote, **kwargs: remote(target))
        monkeypatch.setattr(source_check, "_github_predates_runtime",
                            lambda repository, *a, **k: asked.append(repository))
        source_check._update_refuses(mirror, "b" * 40, tmp_path)
        assert asked == ["KaiKie-labs/liaq-agent"] * 2

    def test_liaq_origin_is_not_synced_with_upstream(self, monkeypatch, tmp_path):
        from hermes_cli import update_cmd_git

        monkeypatch.setattr(update_cmd_git, "_get_origin_url", lambda *a: _LIAQ_URL)
        offered = []
        monkeypatch.setattr(update_cmd_git, "_offer_upstream_remote", lambda *a, **k: offered.append(a))
        assert update_cmd_git._sync_with_upstream_if_needed(["git"], tmp_path, assume_yes=True) is True
        assert offered == []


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


@pytest.mark.platforms("posix")
def test_liaq_convenience_is_recognized_on_republication(tmp_path):
    """A second publish (rerun or update) must own the liaq command it wrote."""
    from hermes_cli import _launchers

    root, out = tmp_path / "checkout", tmp_path / "bin"
    first = _launchers._publish_conveniences(root, out, _launchers.WINDOWS_BIN_LAUNCHERS)
    again = _launchers._publish_conveniences(root, out, _launchers.WINDOWS_BIN_LAUNCHERS)
    assert set(first) == set(again) == {out / name for name in _launchers.WINDOWS_BIN_LAUNCHERS}


@pytest.mark.platforms("posix")
def test_a_wrapper_around_liaq_stays_the_users(tmp_path):
    from hermes_cli import _launchers

    root, out = tmp_path / "checkout", tmp_path / "bin"
    out.mkdir()
    wrapper = f'#!/bin/sh\nexec timeout 30 {root}/.hermes/bin/liaq "$@"\n'
    (out / "liaq").write_text(wrapper)
    assert out / "liaq" not in _launchers._publish_conveniences(root, out, ("liaq",))
    assert (out / "liaq").read_text() == wrapper
    # A `hermes` command the user pointed at liaq is theirs as well.
    alias = f'#!/bin/sh\nexec {root}/.hermes/bin/liaq "$@"\n'
    (out / "hermes").write_text(alias)
    assert out / "hermes" not in _launchers._publish_conveniences(root, out, ("hermes",))
    assert (out / "hermes").read_text() == alias
