"""Liaq product identity: establishes Liaq as the assistant's product identity
when ``_LIAQ_COMMAND=1``, absent for Hermes.

Drives the real ``build_system_prompt_parts`` path (not a helper or source
grep) and asserts isolation: Liaq's prompt names Liaq (developed by KaiKie) as
the assistant's identity with no contradictory Hermes self-identification;
Hermes gets exactly its original prompt when ``_LIAQ_COMMAND`` is unset.
"""

import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from agent.system_prompt import build_system_prompt, build_system_prompt_parts
from hermes_cli.default_soul import DEFAULT_SOUL_MD


def _make_agent(**overrides):
    base = dict(
        load_soul_identity=False,
        skip_context_files=False,
        valid_tool_names=[],
        _task_completion_guidance=False,
        _parallel_tool_call_guidance=False,
        _tool_use_enforcement=False,
        _environment_probe=False,
        _kanban_worker_guidance="",
        _memory_store=None,
        _memory_manager=None,
        model="",
        provider="",
        platform="",
        pass_session_id=False,
        session_id="",
        _emit_status=lambda *_args, **_kwargs: None,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _stable(agent, monkeypatch):
    """Build the stable tier with context-file/environment bits neutralised."""
    with (
        patch("agent.prompt_builder.load_soul_md", return_value=""),
        patch("agent.prompt_builder.build_environment_hints", return_value=""),
        patch("agent.prompt_builder.build_context_files_prompt", return_value=""),
    ):
        return build_system_prompt_parts(agent)["stable"]


class TestLiaqIdentityEstablishesLiaq:
    """Liaq's assembled prompt must name Liaq (developed by KaiKie) as the assistant's identity."""

    def test_liaq_names_itself_as_liaq(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        stable = _stable(_make_agent(), monkeypatch)
        assert "You are Liaq, developed by KaiKie" in stable

    def test_liaq_full_prompt_establishes_liaq_identity(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        with (
            patch("agent.prompt_builder.load_soul_md", return_value=""),
            patch("agent.prompt_builder.build_environment_hints", return_value=""),
            patch("agent.prompt_builder.build_context_files_prompt", return_value=""),
        ):
            full = build_system_prompt(_make_agent())
        assert "You are Liaq, developed by KaiKie" in full

    def test_liaq_instructs_not_to_volunteer_identity(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        stable = _stable(_make_agent(), monkeypatch)
        assert "Do not volunteer your identity or introduce yourself unless" in stable
        assert "the user asks who you are or what powers you" in stable


class TestLiaqNoContradictoryHermesIdentity:
    """Liaq's prompt must not contain a conflicting first-person Hermes self-identity."""

    def test_liaq_prompt_has_no_hermes_self_identity(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        stable = _stable(_make_agent(), monkeypatch)
        # Hermes's original self-identification must not appear as Liaq's own identity.
        assert "You are Hermes Agent, built by Nous Research." not in stable

    def test_liaq_identifies_as_liaq_not_liaq_runtime(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        stable = _stable(_make_agent(), monkeypatch)
        # Liaq is simply "Liaq", not "Liaq Runtime" or "Hermes Agent".
        assert "You are Liaq," in stable
        assert "Liaq Runtime" not in stable
        assert "built on the Hermes Agent runtime by Nous Research" not in stable

    def test_liaq_references_kaikie_as_developer(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        stable = _stable(_make_agent(), monkeypatch)
        # KaiKie is the developer; Liaq's own identity does not name Hermes/Nous.
        assert "developed by KaiKie" in stable
        # Hermes/Nous may appear in technical help guidance, but never as Liaq's self-identity.
        assert "You are Hermes Agent, built by Nous Research." not in stable

    def test_liaq_does_not_force_introductions(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        stable = _stable(_make_agent(), monkeypatch)
        assert "I'm Liaq" not in stable
        assert "Hello, I'm Liaq" not in stable
        assert "Greetings" not in stable
        assert "revolutionary" not in stable.lower()
        assert "cutting-edge" not in stable.lower()


class TestHermesUnchanged:
    """Hermes must receive exactly its original system prompt when _LIAQ_COMMAND is unset."""

    def test_hermes_identity_unchanged(self, monkeypatch):
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        stable = _stable(_make_agent(), monkeypatch)
        assert "You are Hermes Agent, built by Nous Research." in stable

    def test_hermes_no_liaq_identity(self, monkeypatch):
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        stable = _stable(_make_agent(), monkeypatch)
        assert "Liaq Runtime" not in stable
        assert "You are Liaq," not in stable
        assert "Do not volunteer your identity" not in stable

    def test_hermes_prompt_identical_with_and_without_liaq_env(self, monkeypatch):
        """Hermes gets exactly the same stable prompt regardless of _LIAQ_COMMAND
        (when env is unset, Liaq's presence/absence in the environment must not change Hermes's prompt)."""
        agent_kwargs = dict(valid_tool_names=[])
        with (
            patch("agent.prompt_builder.load_soul_md", return_value=""),
            patch("agent.prompt_builder.build_environment_hints", return_value=""),
            patch("agent.prompt_builder.build_context_files_prompt", return_value=""),
        ):
            monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
            hermes_stable = build_system_prompt_parts(_make_agent(**agent_kwargs))["stable"]
            monkeypatch.setenv("_LIAQ_COMMAND", "1")
            # Build a Liaq prompt separately to confirm it differs, then restore Hermes env.
            liaq_stable = build_system_prompt_parts(_make_agent(**agent_kwargs))["stable"]
            monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
            hermes_stable_again = build_system_prompt_parts(_make_agent(**agent_kwargs))["stable"]
        # Hermes's prompt must be byte-identical across the env switch.
        assert hermes_stable == hermes_stable_again
        # Liaq's prompt must differ from Hermes's (different identity).
        assert hermes_stable != liaq_stable
        assert "You are Hermes Agent, built by Nous Research." in hermes_stable
        assert "You are Liaq," in liaq_stable


class TestLiaqIdentityIsolation:
    def test_switching_env_changes_identity(self, monkeypatch):
        agent = _make_agent()
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        assert "You are Liaq," not in _stable(agent, monkeypatch)
        assert "You are Hermes Agent, built by Nous Research." in _stable(agent, monkeypatch)
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert "You are Liaq," in _stable(agent, monkeypatch)
        assert "You are Hermes Agent, built by Nous Research." not in _stable(agent, monkeypatch)
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        assert "You are Liaq," not in _stable(agent, monkeypatch)
        assert "You are Hermes Agent, built by Nous Research." in _stable(agent, monkeypatch)

    def test_no_import_time_side_effects(self):
        """Importing the system-prompt module must not read or set _LIAQ_COMMAND."""
        before = dict(os.environ)
        import agent.system_prompt  # noqa: F401
        after = dict(os.environ)
        assert before == after


class TestLiaqIdentityWithSoulPresent:
    """Liaq's product identity must win even when SOUL.md is present.

    SOUL.md is identity slot #1 and takes precedence over the no-SOUL fallback
    that the previous fix only covered, so any present SOUL.md had been letting
    the Hermes identity reach Liaq. These tests drive the real
    build_system_prompt_parts path against a temp home.
    """

    def _stable_with_real_soul(self, monkeypatch, agent, home):
        with (
            patch("agent.system_prompt._agent_home", return_value=home),
            patch("agent.prompt_builder.build_environment_hints", return_value=""),
            patch("agent.prompt_builder.build_context_files_prompt", return_value=""),
        ):
            return build_system_prompt_parts(agent)["stable"]

    def test_liaq_default_seeded_soul_corrected_in_memory(self, monkeypatch, tmp_path):
        """Auto-seeded Hermes default SOUL.md -> Liaq identity in memory, disk untouched."""
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        home = tmp_path / "home"; home.mkdir()
        (home / "SOUL.md").write_text(DEFAULT_SOUL_MD, encoding="utf-8")
        agent = _make_agent(_session_db=SimpleNamespace(db_path=str(home / "state.db")))
        stable = self._stable_with_real_soul(monkeypatch, agent, home)
        assert "You are Liaq, developed by KaiKie" in stable
        assert "You are Hermes Agent, built by Nous Research." not in stable
        assert "Do not volunteer your identity or introduce yourself unless" in stable
        # Liaq never rewrites a shared SOUL.md on disk.
        assert (home / "SOUL.md").read_text(encoding="utf-8") == DEFAULT_SOUL_MD

    def test_liaq_customized_soul_retains_personality_and_liaq_identity(self, monkeypatch, tmp_path):
        """User-customized SOUL.md: personality preserved, Liaq identity authoritative."""
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        home = tmp_path / "home"; home.mkdir()
        (home / "SOUL.md").write_text(
            "You speak like a friendly coworker who happens to know everything.\n", encoding="utf-8"
        )
        agent = _make_agent(_session_db=SimpleNamespace(db_path=str(home / "state.db")))
        stable = self._stable_with_real_soul(monkeypatch, agent, home)
        assert "You are Liaq, developed by KaiKie" in stable
        assert "friendly coworker" in stable
        assert "You are Hermes Agent, built by Nous Research." not in stable
        assert (home / "SOUL.md").read_text(encoding="utf-8").startswith("You speak like a friendly coworker")

    def test_liaq_customized_soul_with_hermes_identity_corrected(self, monkeypatch, tmp_path):
        """A customized SOUL.md that names Hermes Agent is corrected to Liaq in place."""
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        home = tmp_path / "home"; home.mkdir()
        (home / "SOUL.md").write_text("You are Hermes Agent, built by Nous Research. Be concise.\n", encoding="utf-8")
        agent = _make_agent(_session_db=SimpleNamespace(db_path=str(home / "state.db")))
        stable = self._stable_with_real_soul(monkeypatch, agent, home)
        assert "You are Liaq, developed by KaiKie" in stable
        assert "Be concise." in stable
        assert "You are Hermes Agent, built by Nous Research." not in stable
        # The user's file is preserved; only the in-memory identity statement is corrected.
        assert (home / "SOUL.md").read_text(encoding="utf-8").startswith("You are Hermes Agent")

    def test_liaq_no_soul_uses_liaq_fallback(self, monkeypatch, tmp_path):
        """No SOUL.md -> Liaq fallback identity (the branch the previous fix covered)."""
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        home = tmp_path / "home"; home.mkdir()
        agent = _make_agent(_session_db=SimpleNamespace(db_path=str(home / "state.db")))
        stable = self._stable_with_real_soul(monkeypatch, agent, home)
        assert "You are Liaq, developed by KaiKie" in stable
        assert "You are Hermes Agent, built by Nous Research." not in stable

    def test_liaq_hermes_unchanged_with_default_seeded_soul(self, monkeypatch, tmp_path):
        """Hermes keeps its exact identity when SOUL.md is the Hermes default (shared home)."""
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        home = tmp_path / "home"; home.mkdir()
        (home / "SOUL.md").write_text(DEFAULT_SOUL_MD, encoding="utf-8")
        agent = _make_agent(_session_db=SimpleNamespace(db_path=str(home / "state.db")))
        stable = self._stable_with_real_soul(monkeypatch, agent, home)
        assert "You are Hermes Agent, built by Nous Research." in stable
        assert "You are Liaq," not in stable
        assert "Do not volunteer your identity" not in stable
        assert (home / "SOUL.md").read_text(encoding="utf-8") == DEFAULT_SOUL_MD
