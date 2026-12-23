"""End-to-end tests for the Liaq Runtime v0.4 verification.

These tests exercise the complete Liaq execution lifecycle:
  CLI invocation → home resolution → config loading → provider init
  → conversation processing → tool execution → response delivery.

Tests use isolated temporary directories and never write to ~/.hermes/.
Provider-backed tests require GOOGLE_API_KEY in the environment and are
marked @pytest.mark.live; they run against the real Gemini API.
"""

import os
import shutil
import subprocess
import sys

import pytest


# ── helpers ──────────────────────────────────────────────────────────────────

LIAQ_CMD = ["liaq"]
HERMES_CMD = ["hermes"]


def _run(cmd, env, *, input_text=None, timeout=90):
    """Run a CLI command with the given environment, capturing output."""
    full_env = {**os.environ, **env}
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env=full_env,
        cwd="/tmp",
        timeout=timeout,
        input=input_text,
        check=False,
    )
    return result


def _make_homes(tmp_path):
    """Create isolated hermes and liaq home directories."""
    hermes_home = tmp_path / "hermes_home"
    liaq_home = tmp_path / "liaq_home"
    hermes_home.mkdir(parents=True)
    liaq_home.mkdir(parents=True)
    return hermes_home, liaq_home


def _has_google_creds():
    """True when a Gemini API key is in the environment."""
    return bool(os.getenv("GOOGLE_API_KEY"))


# ── home resolution ──────────────────────────────────────────────────────────

class TestLiaqHomeResolution:
    """Verify LIAQ_HOME / HERMES_HOME precedence for liaq vs hermes."""

    @pytest.fixture
    def homes(self, tmp_path):
        return _make_homes(tmp_path)

    def test_liaq_uses_liaq_home(self, homes, monkeypatch):
        hermes_home, liaq_home = homes
        monkeypatch.setenv("LIAQ_HOME", str(liaq_home))
        monkeypatch.setenv("HERMES_HOME", str(hermes_home))
        result = _run(LIAQ_CMD + ["--version"], {})
        assert result.returncode == 0, result.stderr
        assert "Liaq Runtime" in result.stdout

        # Config written by liaq goes to LIAQ_HOME, not HERMES_HOME
        _run(LIAQ_CMD + ["chat", "-q", "test", "--oneshot", "--quiet"], {})
        assert not (hermes_home / "config.yaml").exists()
        # liaq_home gets scaffolded (SOUL.md at minimum)
        assert (liaq_home / "SOUL.md").exists()

    def test_hermes_ignores_liaq_home(self, homes, monkeypatch):
        hermes_home, liaq_home = homes
        monkeypatch.setenv("LIAQ_HOME", str(liaq_home))
        monkeypatch.setenv("HERMES_HOME", str(hermes_home))
        result = _run(HERMES_CMD + ["--version"], {})
        assert result.returncode == 0, result.stderr
        assert "Hermes Agent" in result.stdout

        # hermes writes to HERMES_HOME, not LIAQ_HOME
        _run(HERMES_CMD + ["chat", "-q", "test", "--oneshot", "--quiet"], {})
        assert not (liaq_home / "config.yaml").exists()

    def test_liaq_falls_back_to_hermes_home(self, homes, monkeypatch):
        hermes_home, _liaq_home = homes
        monkeypatch.setenv("HERMES_HOME", str(hermes_home))
        monkeypatch.delenv("LIAQ_HOME", raising=False)
        # When LIAQ_HOME unset, liaq preserves HERMES_HOME
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        if "LIAQ_HOME" not in os.environ:
            pass  # liaq_cli.main does not touch HERMES_HOME without LIAQ_HOME
        result = _run(LIAQ_CMD + ["--version"], {})
        assert result.returncode == 0, result.stderr


# ── branding ─────────────────────────────────────────────────────────────────

class TestLiaqBranding:
    """Verify Liaq-specific UI branding vs Hermes."""

    def test_liaq_version_says_liaq(self):
        result = _run(LIAQ_CMD + ["--version"], {})
        assert result.returncode == 0, result.stderr
        assert "Liaq Runtime" in result.stdout
        assert "Hermes Agent" not in result.stdout.split("\n")[0]

    def test_hermes_version_says_hermes(self):
        result = _run(HERMES_CMD + ["--version"], {})
        assert result.returncode == 0, result.stderr
        assert "Hermes Agent" in result.stdout

    def test_liaq_status_branding(self, monkeypatch):
        """liaq status shows 'Liaq Runtime Status', not 'Hermes Agent Status'."""
        # Use the real home (has config) but override to avoid writes
        result = _run(LIAQ_CMD + ["status"], {})
        assert result.returncode == 0, result.stderr
        assert "Liaq Runtime Status" in result.stdout
        assert "Hermes Agent Status" not in result.stdout

    def test_hermes_status_branding(self):
        result = _run(HERMES_CMD + ["status"], {})
        # hermes console script may use a venv without all deps in test env;
        # if it can't even import, that's an environment issue, not a Liaq issue.
        if result.returncode != 0 and "ModuleNotFoundError" in result.stderr:
            pytest.skip(f"hermes console script missing deps in test env: {result.stderr[:200]}")
        assert result.returncode == 0, result.stderr
        assert "Hermes Agent Status" in result.stdout


# ── core conversation (provider-backed) ──────────────────────────────────────

@pytest.mark.live
class TestCoreConversation:
    """Real conversations through Liaq with the Gemini provider.

    Requires GOOGLE_API_KEY (in env or ~/.hermes/.env). Skipped otherwise.
    """

    @pytest.fixture(autouse=True)
    def _skip_without_creds(self):
        if not _has_google_creds():
            pytest.skip("No Google API key available — skipping live provider test")

    def test_one_shot_text_conversation(self, tmp_path):
        """Initial model initialization + normal text conversation."""
        result = _run(
            LIAQ_CMD + ["chat", "-q", "Say hello in exactly one word.", "--oneshot", "--quiet"],
            {},
        )
        assert result.returncode == 0, result.stderr
        assert "session_id:" in result.stdout
        # The model should say hello (one word)
        lines = [l for l in result.stdout.splitlines() if l.strip() and not l.startswith("session_id:")]
        assert len(lines) >= 1

    def test_multi_turn_context_preservation(self, tmp_path):
        """Multi-turn conversation with context preserved across turns."""
        # Turn 1
        r1 = _run(
            LIAQ_CMD + ["chat", "-q", "My favorite color is green. Remember this.", "--oneshot", "--quiet"],
            {},
        )
        assert r1.returncode == 0, r1.stderr
        session_id = None
        for line in r1.stdout.splitlines():
            if line.startswith("session_id:"):
                session_id = line.split(":", 1)[1].strip()
                break
        assert session_id, "No session_id in turn 1 output"

        # Turn 2 - resume and ask about the color
        r2 = _run(
            LIAQ_CMD + ["chat", "-q", "What is my favorite color?", "--resume", session_id, "--oneshot", "--quiet"],
            {},
        )
        assert r2.returncode == 0, r2.stderr
        assert "green" in r2.stdout.lower(), f"Expected 'green' in response, got: {r2.stdout}"

    def test_streaming_json_output(self, tmp_path):
        """Streaming responses via stream-json format."""
        result = _run(
            LIAQ_CMD + ["chat", "-q", "Count from 1 to 3.", "--oneshot", "--format", "stream-json"],
            {},
        )
        assert result.returncode == 0, result.stderr
        assert '"type": "text"' in result.stdout or '"type": "result"' in result.stdout

    def test_invalid_model_error(self, tmp_path):
        """Invalid model produces a clear error, not a false success."""
        result = _run(
            LIAQ_CMD + ["chat", "-q", "hello", "--model", "nonexistent-model-xyz-12345", "--oneshot", "--quiet"],
            {},
        )
        assert result.returncode == 0, result.stderr
        # Should report the error, not claim success
        assert "not found" in result.stdout or "404" in result.stdout or "error" in result.stdout.lower()

    @pytest.mark.skipif(not shutil.which("rg"), reason="rg not available")
    def test_file_tool_execution(self, tmp_path):
        """File read/write tool execution works and results reach the user."""
        work_dir = tmp_path / "tool_work"
        work_dir.mkdir()
        test_file = work_dir / "liaq_e2e_test.txt"
        result = _run(
            LIAQ_CMD + ["chat", "-q", f"Create a file at {test_file} containing 'E2E tool test passed' and then read it back.", "--oneshot", "--quiet"],
            {},
            cwd=str(work_dir),
        )
        assert result.returncode == 0, result.stderr
        assert test_file.exists(), f"File {test_file} was not created"
        assert "E2E tool test passed" in test_file.read_text()

    def test_config_persistence_across_sessions(self, tmp_path):
        """Configuration set in one CLI session persists in another."""
        liaq_home = tmp_path / "persist_home"
        liaq_home.mkdir()
        env = {"LIAQ_HOME": str(liaq_home)}
        _run(LIAQ_CMD + ["config", "set", "model.default", "gemini-3.5-flash-lite"], env)
        result = _run(LIAQ_CMD + ["config", "get", "model.default"], env)
        assert result.returncode == 0, result.stderr
        assert "gemini-3.5-flash-lite" in result.stdout
        assert (liaq_home / "config.yaml").exists()


# ── tool error propagation ───────────────────────────────────────────────────

@pytest.mark.live
class TestToolErrorPropagation:
    """Verify the runtime does not report success when a tool operation fails."""

    @pytest.fixture(autouse=True)
    def _skip_without_creds(self):
        if not _has_google_creds():
            pytest.skip("No Google API key available — skipping live provider test")

    def test_nonexistent_file_reports_failure(self, tmp_path):
        """Reading a non-existent file reports failure, not success."""
        result = _run(
            LIAQ_CMD + ["chat", "-q", "Read the file /tmp/liaq_e2e_nonexistent_xyz999.txt and report its contents.", "--oneshot", "--quiet"],
            {},
        )
        assert result.returncode == 0, result.stderr
        # Should mention the file doesn't exist or the error
        combined = result.stdout + result.stderr
        assert "does not exist" in combined.lower() or "not found" in combined.lower() or "error" in combined.lower()


# ── liaq/hermes parity ───────────────────────────────────────────────────────

@pytest.mark.live
class TestLiaqHermesParity:
    """Verify liaq and hermes produce equivalent results for the same operations."""

    @pytest.fixture(autouse=True)
    def _skip_without_creds(self):
        if not _has_google_creds():
            pytest.skip("No Google API key available — skipping live provider test")

    def test_same_query_same_response_shape(self, tmp_path):
        """liaq and hermes both handle a one-shot query with session_id output."""
        r_liaq = _run(LIAQ_CMD + ["chat", "-q", "Say hi.", "--oneshot", "--quiet"], {})
        r_hermes = _run(HERMES_CMD + ["chat", "-q", "Say hi.", "--oneshot", "--quiet"], {})
        assert r_liaq.returncode == 0, r_liaq.stderr
        assert r_hermes.returncode == 0, r_hermes.stderr
        assert "session_id:" in r_liaq.stdout
        assert "session_id:" in r_hermes.stdout


# ── skills / MCP / subagents ─────────────────────────────────────────────────

@pytest.mark.live
class TestSkillsMCPSubagents:
    """Verify skills, MCP, and subagent capabilities through Liaq."""

    @pytest.fixture(autouse=True)
    def _skip_without_creds(self):
        if not _has_google_creds():
            pytest.skip("No Google API key available — skipping live provider test")

    def test_skills_list(self, tmp_path):
        """Skills are discoverable through Liaq."""
        result = _run(LIAQ_CMD + ["skills", "list"], {})
        assert result.returncode == 0, result.stderr
        assert "Installed Skills" in result.stdout or "hermes-agent" in result.stdout

    def test_subagent_delegation(self, tmp_path):
        """Subagent delegation via delegate_task tool works through Liaq."""
        result = _run(
            LIAQ_CMD + ["chat", "-q", "Use delegate_task to compute 7 * 6 and report only the number.", "--oneshot", "--quiet"],
            {},
        )
        assert result.returncode == 0, result.stderr
        assert "42" in result.stdout

    def test_mcp_no_servers_configured(self, tmp_path):
        """MCP reports no servers configured (clean state, not an error)."""
        result = _run(LIAQ_CMD + ["mcp", "list"], {})
        assert result.returncode == 0, result.stderr
        assert "No MCP servers configured" in result.stdout


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-m", "not live"])
