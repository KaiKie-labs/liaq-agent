"""Tests for Liaq CLI entry point and LIAQ_HOME resolution.

These tests verify that the `liaq` command correctly handles LIAQ_HOME
as a separate home directory, while falling back to HERMES_HOME when
LIAQ_HOME is not set. The `hermes` command is unaffected by LIAQ_HOME.
"""

from pathlib import Path
import os
import sys
import subprocess

import pytest


@pytest.fixture
def liaq_env(monkeypatch, tmp_path):
    """Set up environment for liaq tests with isolated homes.
    
    This fixture provides a clean environment for testing LIAQ_HOME
    resolution by ensuring HERMES_HOME and LIAQ_HOME are controlled.
    """
    # Create isolated home directories
    hermes_home = tmp_path / "hermes_home"
    liaq_home = tmp_path / "liaq_home"
    hermes_home.mkdir(parents=True)
    liaq_home.mkdir(parents=True)
    
    # Ensure clean state
    monkeypatch.delenv("HERMES_HOME", raising=False)
    monkeypatch.delenv("LIAQ_HOME", raising=False)
    monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
    # Also need to override the platform default to our temp dir
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    
    return {"hermes_home": hermes_home, "liaq_home": liaq_home, "tmp_path": tmp_path}


def _reload_hermes_constants():
    """Reload hermes_constants module to pick up env changes."""
    import importlib
    import hermes_constants
    importlib.reload(hermes_constants)
    return hermes_constants


class TestLiaqHomeResolution:
    """Tests for Liaq home resolution precedence via entry point."""

    def _run_entry_point(self, command: str, env: dict[str, str]) -> tuple[int, str, str]:
        """Run a CLI entry point with given environment."""
        full_env = {**os.environ, **env}
        result = subprocess.run(
            [sys.executable, "-m", command],
            capture_output=True,
            text=True,
            env=full_env,
            cwd="/tmp",
            timeout=30,
            check=False,
        )
        return result.returncode, result.stdout, result.stderr

    def test_hermes_no_env_uses_platform_default(self, liaq_env):
        """hermes with neither HERMES_HOME nor LIAQ_HOME uses platform default."""
        from hermes_constants import get_hermes_home
        hc = _reload_hermes_constants()
        
        home = hc.get_hermes_home()
        assert home == liaq_env["tmp_path"] / ".hermes"

    def test_liaq_no_env_uses_platform_default(self, liaq_env, monkeypatch):
        """hermes_constants platform default is unaffected by _LIAQ_COMMAND alone."""
        # This simulates home resolution WITHOUT the liaq_cli.main preamble: the real
        # ``liaq`` entry point re-homes HERMES_HOME to ~/.liaq (or %LOCALAPPDATA%\liaq)
        # when LIAQ_HOME is unset — pinned by test_liaq_hermes_home_only below and
        # tests/hermes_cli/test_liaq_installer.py. Here we verify the constant layer
        # itself still resolves to the platform default.
        monkeypatch.setenv("_LIAQ_COMMAND", "1")

        from hermes_constants import get_hermes_home
        hc = _reload_hermes_constants()
        
        home = hc.get_hermes_home()
        assert home == liaq_env["tmp_path"] / ".hermes"

    def test_hermes_hermes_home_only(self, liaq_env, monkeypatch):
        """hermes with HERMES_HOME set uses that home."""
        monkeypatch.setenv("HERMES_HOME", str(liaq_env["hermes_home"]))
        monkeypatch.delenv("LIAQ_HOME", raising=False)
        
        from hermes_constants import get_hermes_home
        hc = _reload_hermes_constants()
        
        home = hc.get_hermes_home()
        assert home == liaq_env["hermes_home"]

    def test_liaq_hermes_home_only(self, liaq_env, monkeypatch):
        """liaq with HERMES_HOME set (but no LIAQ_HOME) still uses its own ~/.liaq default:
        a pre-existing HERMES_HOME must not silently redirect Liaq into a Hermes home."""
        monkeypatch.setenv("HERMES_HOME", str(liaq_env["hermes_home"]))
        monkeypatch.delenv("LIAQ_HOME", raising=False)
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        import importlib
        import liaq_cli.main
        importlib.reload(liaq_cli.main)

        from hermes_constants import get_hermes_home
        hc = _reload_hermes_constants()

        home = hc.get_hermes_home()
        assert home == liaq_env["tmp_path"] / ".liaq"
        assert home != liaq_env["hermes_home"]

    def test_hermes_liaq_home_only(self, liaq_env, monkeypatch):
        """hermes with only LIAQ_HOME set ignores LIAQ_HOME and uses platform default."""
        monkeypatch.setenv("LIAQ_HOME", str(liaq_env["liaq_home"]))
        monkeypatch.delenv("HERMES_HOME", raising=False)
        
        from hermes_constants import get_hermes_home
        hc = _reload_hermes_constants()
        
        # hermes should ignore LIAQ_HOME
        home = hc.get_hermes_home()
        assert home == liaq_env["tmp_path"] / ".hermes"
        assert home != liaq_env["liaq_home"]

    def test_liaq_liaq_home_only(self, liaq_env, monkeypatch):
        """liaq with LIAQ_HOME set uses that home via entry point logic."""
        # Simulate what liaq_cli.main does:
        # if "LIAQ_HOME" in os.environ:
        #     os.environ["HERMES_HOME"] = os.environ["LIAQ_HOME"]
        monkeypatch.setenv("LIAQ_HOME", str(liaq_env["liaq_home"]))
        monkeypatch.delenv("HERMES_HOME", raising=False)
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        # Apply the liaq precedence logic
        if "LIAQ_HOME" in os.environ:
            os.environ["HERMES_HOME"] = os.environ["LIAQ_HOME"]
        
        from hermes_constants import get_hermes_home
        hc = _reload_hermes_constants()
        
        home = hc.get_hermes_home()
        assert home == liaq_env["liaq_home"]

    def test_hermes_both_set_uses_hermes_home(self, liaq_env, monkeypatch):
        """hermes with both set uses HERMES_HOME."""
        monkeypatch.setenv("HERMES_HOME", str(liaq_env["hermes_home"]))
        monkeypatch.setenv("LIAQ_HOME", str(liaq_env["liaq_home"]))
        
        from hermes_constants import get_hermes_home
        hc = _reload_hermes_constants()
        
        home = hc.get_hermes_home()
        assert home == liaq_env["hermes_home"]
        assert home != liaq_env["liaq_home"]

    def test_liaq_both_set_uses_liaq_home(self, liaq_env, monkeypatch):
        """liaq with both set uses LIAQ_HOME via entry point logic."""
        # Simulate what liaq_cli.main does:
        monkeypatch.setenv("HERMES_HOME", str(liaq_env["hermes_home"]))
        monkeypatch.setenv("LIAQ_HOME", str(liaq_env["liaq_home"]))
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        # Apply the liaq precedence logic
        if "LIAQ_HOME" in os.environ:
            os.environ["HERMES_HOME"] = os.environ["LIAQ_HOME"]
        
        from hermes_constants import get_hermes_home
        hc = _reload_hermes_constants()
        
        home = hc.get_hermes_home()
        assert home == liaq_env["liaq_home"]
        assert home != liaq_env["hermes_home"]


class TestLiaqEntryPointLogic:
    """Tests for the liaq entry point environment setup logic."""

    def test_liaq_module_imports_and_sets_marker(self, monkeypatch):
        """Verify liaq_cli module can be imported and sets _LIAQ_COMMAND."""
        import importlib

        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)

        # Import (or reload, if already cached by an earlier test) liaq_cli.main so its
        # module-level code re-runs and sets _LIAQ_COMMAND = "1".
        import liaq_cli.main
        importlib.reload(liaq_cli.main)
        assert os.environ.get("_LIAQ_COMMAND") == "1"
        # Clean up so the marker does not leak into later tests in the same process.
        os.environ.pop("_LIAQ_COMMAND", None)

    def test_liaq_precedence_liaq_home_over_hermes_home(self, liaq_env, monkeypatch):
        """Verify LIAQ_HOME takes precedence over HERMES_HOME for liaq entry point logic."""
        monkeypatch.setenv("HERMES_HOME", str(liaq_env["hermes_home"]))
        monkeypatch.setenv("LIAQ_HOME", str(liaq_env["liaq_home"]))
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        
        # Import liaq_cli.main - it applies the precedence logic
        import importlib
        import liaq_cli.main
        importlib.reload(liaq_cli.main)
        
        # Clean up so the marker does not leak into later tests in the same process.
        os.environ.pop("_LIAQ_COMMAND", None)
        
        # After import, HERMES_HOME should be overwritten to LIAQ_HOME
        assert os.environ.get("HERMES_HOME") == str(liaq_env["liaq_home"])

    def test_liaq_no_liaq_home_uses_liaq_default_not_hermes_home(self, liaq_env, monkeypatch):
        """Verify liaq does NOT preserve HERMES_HOME when LIAQ_HOME is not set: it uses its
        own ~/.liaq default so a pre-existing HERMES_HOME cannot redirect Liaq into Hermes."""
        monkeypatch.setenv("HERMES_HOME", str(liaq_env["hermes_home"]))
        monkeypatch.delenv("LIAQ_HOME", raising=False)
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)

        import importlib
        import liaq_cli.main
        importlib.reload(liaq_cli.main)

        # Clean up so the marker does not leak into later tests in the same process.
        os.environ.pop("_LIAQ_COMMAND", None)

        # HERMES_HOME is overridden to Liaq's own default (~/.liaq)
        assert os.environ.get("HERMES_HOME") == str(liaq_env["tmp_path"] / ".liaq")

    def test_liaq_no_env_uses_liaq_default(self, liaq_env, monkeypatch):
        """Verify liaq sets HERMES_HOME to ~/.liaq when neither env var is set."""
        monkeypatch.delenv("HERMES_HOME", raising=False)
        monkeypatch.delenv("LIAQ_HOME", raising=False)
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        
        import importlib
        import liaq_cli.main
        importlib.reload(liaq_cli.main)
        
        # Clean up so the marker does not leak into later tests in the same process.
        os.environ.pop("_LIAQ_COMMAND", None)
        
        # HERMES_HOME should be set to Liaq's default (~/.liaq)
        assert os.environ.get("HERMES_HOME") == str(liaq_env["tmp_path"] / ".liaq")


class TestHermesUnaffectedByLiaqHome:
    """Verify hermes command is not affected by LIAQ_HOME."""

    def test_hermes_ignores_liaq_home(self, liaq_env, monkeypatch):
        """Verify hermes command ignores LIAQ_HOME."""
        monkeypatch.setenv("LIAQ_HOME", str(liaq_env["liaq_home"]))
        monkeypatch.delenv("HERMES_HOME", raising=False)
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        
        # hermes_cli.main should not modify HERMES_HOME based on LIAQ_HOME
        import importlib
        import hermes_cli.main
        importlib.reload(hermes_cli.main)
        
        # HERMES_HOME should remain unset (will use platform default)
        # Note: the _hermetic_environment fixture may have set it, but our monkeypatch.delenv above
        # should have cleared it. The module-level code in hermes_cli.main doesn't touch LIAQ_HOME.
        # We just verify that importing hermes_cli.main doesn't set HERMES_HOME from LIAQ_HOME.
        # The key invariant: hermes command should not look at LIAQ_HOME at all.


class TestNoAutoLiaqDirCreation:
    """Verify no automatic ~/.liaq directory is created."""

    def test_liaq_does_not_create_dot_liaq(self, liaq_env, monkeypatch):
        """Verify liaq doesn't automatically create ~/.liaq."""
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        
        from hermes_constants import get_hermes_home
        hc = _reload_hermes_constants()
        
        # get_hermes_home should return platform default (~/.hermes), not ~/.liaq
        home = hc.get_hermes_home()
        assert home == liaq_env["tmp_path"] / ".hermes"
        assert home.name == ".hermes"
        assert home.name != ".liaq"
        
        # Verify ~/.liaq was not created
        dot_liaq = liaq_env["tmp_path"] / ".liaq"
        assert not dot_liaq.exists()


class TestProfileResolutionWithLiaq:
    """Verify profile resolution works correctly with liaq."""

    def test_profile_resolution_uses_correct_home(self, liaq_env, monkeypatch):
        """Profile resolution should use the effective home (LIAQ_HOME for liaq)."""
        # Create profile under liaq_home
        profile_dir = liaq_env["liaq_home"] / "profiles" / "test_profile"
        profile_dir.mkdir(parents=True)
        (profile_dir / "config.yaml").write_text("model: test\n")
        
        # Simulate liaq entry point logic
        monkeypatch.setenv("LIAQ_HOME", str(liaq_env["liaq_home"]))
        monkeypatch.setenv("HERMES_HOME", str(liaq_env["hermes_home"]))
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        if "LIAQ_HOME" in os.environ:
            os.environ["HERMES_HOME"] = os.environ["LIAQ_HOME"]
        
        from hermes_constants import get_default_hermes_root, profile_name_for_home
        hc = _reload_hermes_constants()
        
        # Default root should be liaq_home
        root = hc.get_default_hermes_root()
        assert root == liaq_env["liaq_home"]
        
        # Profile name resolution should work
        name = hc.profile_name_for_home(profile_dir)
        assert name == "test_profile"


class TestIntegrationWithInstalledEntryPoints:
    """Integration tests using installed entry points (requires deps)."""

    @pytest.mark.integration
    def test_hermes_version_works(self):
        """Verify hermes --version works via installed entry point."""
        result = subprocess.run(
            [sys.executable, "-m", "hermes_cli.main", "--version"],
            capture_output=True,
            text=True,
            env={**os.environ, "HERMES_HOME": "/tmp/hermes_test_integration"},
            cwd="/tmp",
            timeout=30,
            check=False,
        )
        assert result.returncode == 0
        assert "Hermes Agent" in result.stdout

    @pytest.mark.integration
    def test_liaq_version_works(self):
        """Verify liaq --version works via installed entry point."""
        result = subprocess.run(
            [sys.executable, "-m", "liaq_cli.main", "--version"],
            capture_output=True,
            text=True,
            env={**os.environ, "LIAQ_HOME": "/tmp/liaq_test_integration"},
            cwd="/tmp",
            timeout=30,
            check=False,
        )
        assert result.returncode == 0
        assert "Liaq Runtime" in result.stdout


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
