"""Liaq Runtime failure and recovery regression tests.

These tests verify that Liaq reports failures accurately and never claims
success when an operation failed or its result could not be verified.

All tests run without external credentials (no GOOGLE_API_KEY required).
Provider-backed conversations use an unreachable local endpoint so the
failure path is exercised hermetically.

Tests use isolated temporary directories and never write to ~/.hermes/.
"""

from __future__ import annotations

import os
import subprocess

import pytest

LIAQ_CMD = ["liaq"]
HERMES_CMD = ["hermes"]


def _run(cmd, env, *, input_text=None, timeout=90):
    """Run a CLI command with the given environment, capturing output."""
    full_env = {**os.environ, **env}
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env=full_env,
        cwd="/tmp",
        timeout=timeout,
        input=input_text,
        check=False,
    )


def _make_homes(tmp_path):
    """Create isolated hermes and liaq home directories."""
    hermes_home = tmp_path / "hermes_home"
    liaq_home = tmp_path / "liaq_home"
    hermes_home.mkdir(parents=True)
    liaq_home.mkdir(parents=True)
    return hermes_home, liaq_home


def _set(liaq_home, key, value):
    """Set a liaq config key via the CLI (exercises config persistence)."""
    return _run(LIAQ_CMD + ["config", "set", key, value], {"LIAQ_HOME": str(liaq_home)})


# ── no-credential / no-provider failures ──────────────────────────────────

class TestLiaqNoCredentialsFailure:
    """Liaq must fail clearly (never falsely succeed) when nothing is configured."""

    def test_no_credentials_reports_failure_not_success(self, tmp_path):
        """A fresh liaq home with no providers fails the chat with a clear message."""
        _, liaq_home = _make_homes(tmp_path)
        result = _run(LIAQ_CMD + ["chat", "-q", "hello", "--oneshot", "--quiet"],
                      {"LIAQ_HOME": str(liaq_home)})
        combined = result.stdout + result.stderr
        assert result.returncode != 0, f"expected failure, got rc={result.returncode}: {combined}"
        # Must not claim the message was sent/delivered; report the config gap clearly.
        assert "isn't configured" in combined.lower() or "not sent" in combined.lower(), combined
        # No config should have been written (nothing succeeded).
        assert not (liaq_home / "config.yaml").exists()

    def test_hermes_also_fails_without_credentials(self, tmp_path):
        """Hermes behaves the same way: no credentials is a clear failure, not success."""
        hermes_home, _ = _make_homes(tmp_path)
        result = _run(HERMES_CMD + ["chat", "-q", "hello", "--oneshot", "--quiet"],
                      {"HERMES_HOME": str(hermes_home)})
        assert result.returncode != 0, result.stdout + result.stderr


# ── unreachable provider endpoint ─────────────────────────────────────────

class TestLiaqUnreachableProvider:
    """A configured-but-unreachable provider must surface a failure, not silence it."""

    def _dead_endpoint_home(self, tmp_path):
        _, liaq_home = _make_homes(tmp_path)
        assert _set(liaq_home, "model.provider", "custom").returncode == 0
        assert _set(liaq_home, "model.base_url", "http://127.0.0.1:1/discard").returncode == 0
        assert _set(liaq_home, "model.default", "dead-model").returncode == 0
        return liaq_home

    def test_dead_endpoint_reports_failure_not_success(self, tmp_path):
        liaq_home = self._dead_endpoint_home(tmp_path)
        result = _run(LIAQ_CMD + ["chat", "-q", "hello", "--oneshot", "--quiet"],
                      {"LIAQ_HOME": str(liaq_home)})
        combined = result.stdout + result.stderr
        assert result.returncode != 0, f"expected failure, got rc={result.returncode}: {combined}"
        assert "not sent" in combined.lower() or "couldn't" in combined.lower(), combined
        assert "model connection" in combined.lower() or "connection" in combined.lower(), combined

    def test_dead_endpoint_is_repeatable_and_does_not_crash(self, tmp_path):
        """Repeated attempts against the dead endpoint fail the same way each time."""
        liaq_home = self._dead_endpoint_home(tmp_path)
        for _ in range(2):
            result = _run(LIAQ_CMD + ["chat", "-q", "hello", "--oneshot", "--quiet"],
                          {"LIAQ_HOME": str(liaq_home)})
            assert result.returncode != 0, result.stdout + result.stderr
            assert "not sent" in (result.stdout + result.stderr).lower()


# ── liaq / hermes home isolation under failure ────────────────────────────

class TestLiaqHomeIsolationUnderFailure:
    """A liaq failure must not leak writes into the hermes home (and vice versa)."""

    def test_liaq_failure_writes_to_liaq_home_only(self, tmp_path):
        hermes_home, liaq_home = _make_homes(tmp_path)
        env = {"LIAQ_HOME": str(liaq_home), "HERMES_HOME": str(hermes_home)}
        _run(LIAQ_CMD + ["chat", "-q", "hello", "--oneshot", "--quiet"], env)
        # liaq's own home gets scaffolded (SOUL.md at minimum) even on failed setup.
        assert (liaq_home / "SOUL.md").exists()
        # Nothing was written into the hermes home by the liaq invocation.
        assert not (hermes_home / "config.yaml").exists()

    def test_hermes_ignores_liaq_home_on_failure(self, tmp_path):
        hermes_home, liaq_home = _make_homes(tmp_path)
        env = {"LIAQ_HOME": str(liaq_home), "HERMES_HOME": str(hermes_home)}
        _run(HERMES_CMD + ["chat", "-q", "hello", "--oneshot", "--quiet"], env)
        assert not (liaq_home / "config.yaml").exists()


# ── doctor / diagnostics ──────────────────────────────────────────────────

class TestLiaqDoctor:
    """``liaq doctor`` must run and report without crashing in a bare home."""

    def test_doctor_runs_without_credentials(self, tmp_path):
        _, liaq_home = _make_homes(tmp_path)
        result = _run(LIAQ_CMD + ["doctor"], {"LIAQ_HOME": str(liaq_home)})
        # Doctor returns nonzero when issues are found, but must not crash.
        assert result.returncode in (0, 1), result.stdout + result.stderr
        assert "Liaq Doctor" in result.stdout or "Liaq Runtime" in result.stdout


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-m", "not live"])
