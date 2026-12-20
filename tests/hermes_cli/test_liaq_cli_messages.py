"""Regression tests for Liaq-facing CLI messages.

Verifies that when invoked through the Liaq entry point (``_LIAQ_COMMAND=1``),
user-facing command guidance says ``liaq`` instead of ``hermes``:

* the top-level help epilogue examples,
* the ``--provider`` help text,
* doctor guidance messages.

When invoked as Hermes (``_LIAQ_COMMAND`` unset), the original ``hermes``
guidance is preserved. No live provider, network, or Hermes installation is
required.
"""

import os

import pytest

from hermes_cli.product_identity import cli_cmd, is_liaq


@pytest.mark.parametrize("env_value,expected_cmd", [
    ("1", "liaq"),
    (None, "hermes"),
])
def test_cli_cmd_matches_entry_point(monkeypatch, env_value, expected_cmd):
    if env_value is None:
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
    else:
        monkeypatch.setenv("_LIAQ_COMMAND", env_value)
    assert is_liaq() is (expected_cmd == "liaq")
    assert cli_cmd() == expected_cmd


class TestTopLevelHelpEpigramIsProductAware:
    """``build_top_level_parser`` help epilog must use the active entry point."""

    def _epilog(self, monkeypatch, liaq: bool) -> str:
        if liaq:
            monkeypatch.setenv("_LIAQ_COMMAND", "1")
        else:
            monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        from hermes_cli._parser import build_top_level_parser
        parser, _subparsers, _chat = build_top_level_parser()
        return parser.epilog or ""

    def test_liaq_help_shows_liaq_examples(self, monkeypatch):
        epilog = self._epilog(monkeypatch, liaq=True)
        assert "liaq setup" in epilog
        assert "liaq model" in epilog
        assert "liaq gateway" in epilog
        assert "liaq config set model gpt-4" in epilog
        assert "hermes setup" not in epilog
        assert "hermes model" not in epilog

    def test_hermes_help_shows_hermes_examples(self, monkeypatch):
        epilog = self._epilog(monkeypatch, liaq=False)
        assert "hermes setup" in epilog
        assert "hermes model" in epilog
        assert "hermes gateway" in epilog
        assert "liaq setup" not in epilog
        assert "liaq model" not in epilog


class TestProviderHelpIsProductAware:
    """The ``--provider`` help text must name the active entry point's setup."""

    def _provider_help(self, monkeypatch, liaq: bool) -> str:
        if liaq:
            monkeypatch.setenv("_LIAQ_COMMAND", "1")
        else:
            monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        from hermes_cli._parser import build_top_level_parser
        parser, _subparsers, _chat = build_top_level_parser()
        action = next(a for a in parser._actions if a.dest == "provider")
        return action.help or ""

    def test_liaq_provider_help(self, monkeypatch):
        help_text = self._provider_help(monkeypatch, liaq=True)
        assert "liaq setup" in help_text
        assert "hermes setup" not in help_text

    def test_hermes_provider_help(self, monkeypatch):
        help_text = self._provider_help(monkeypatch, liaq=False)
        assert "hermes setup" in help_text
        assert "liaq setup" not in help_text


class TestDoctorMessagesAreProductAware:
    """Doctor guidance must name the active entry point's setup command."""

    def test_env_file_missing_uses_active_cmd(self, monkeypatch, tmp_path):
        """Missing .env (both homes) reports '{cmd} setup' to create .env."""
        monkeypatch.setenv("_LIAQ_COMMAND", "1")

        hermes_home = tmp_path / "hermes_home"  # no .env, no config.yaml
        hermes_home.mkdir()
        project_root = tmp_path / "project_root"  # no .env
        project_root.mkdir()

        import hermes_cli.doctor as doctor_mod
        monkeypatch.setattr(doctor_mod, "HERMES_HOME", hermes_home, raising=False)
        monkeypatch.setattr(doctor_mod, "PROJECT_ROOT", project_root, raising=False)
        monkeypatch.setattr(doctor_mod, "_DHH", str(hermes_home), raising=False)

        from hermes_cli.doctor_config import _check_env_file
        result = _check_env_file(False)

        assert any("liaq setup" in issue and "create .env" in issue for issue in result.issues), result.issues
        assert not any("hermes setup" in issue for issue in result.issues)


class TestChatHelpIsProductAware:
    """``liaq chat --help`` must not expose Hermes Agent branding."""

    def _chat_help(self, monkeypatch, liaq: bool) -> str:
        if liaq:
            monkeypatch.setenv("_LIAQ_COMMAND", "1")
        else:
            monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        from hermes_cli._parser import build_top_level_parser
        _parser, _subparsers, chat = build_top_level_parser()
        return chat.format_help()

    def test_liaq_chat_help_no_hermes_agent(self, monkeypatch):
        help_text = self._chat_help(monkeypatch, liaq=True)
        assert "Hermes Agent" not in help_text, help_text
        assert "Liaq Runtime" in help_text, help_text

    def test_hermes_chat_help_keeps_hermes_agent(self, monkeypatch):
        help_text = self._chat_help(monkeypatch, liaq=False)
        assert "Hermes Agent" in help_text, help_text


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-v"]))
