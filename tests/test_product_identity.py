"""Tests for the shared product identity module.

Verifies that hermes_cli.product_identity is a single, consistent source of
truth for product identity (name, icon, command, description, terminal icon,
palette, terminal logo, logo SVG) for both Hermes Agent and Liaq Runtime,
with no import-time side effects.
"""

import os

import pytest

from hermes_cli.product_identity import (
    PRODUCTS,
    active_product,
    cli_cmd,
    is_liaq,
    product_icon,
    product_name,
    product_palette,
    product_terminal_icon,
    product_terminal_logo,
    product_terminal_logo_ascii,
    product_logo_svg,
)


class TestProductIdentityDefault:
    """Default identity when _LIAQ_COMMAND is not set (Hermes)."""

    def test_is_liaq_false_without_env(self, monkeypatch):
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        assert is_liaq() is False

    def test_product_name_hermes_without_env(self, monkeypatch):
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        assert product_name() == "Hermes Agent"

    def test_product_icon_hermes_without_env(self, monkeypatch):
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        assert product_icon() == "☤"

    def test_product_terminal_icon_hermes_without_env(self, monkeypatch):
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        assert product_terminal_icon() == "☤"

    def test_cli_cmd_hermes_without_env(self, monkeypatch):
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        assert cli_cmd() == "hermes"

    def test_active_product_hermes_without_env(self, monkeypatch):
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        assert active_product() is PRODUCTS["hermes"]

    def test_palette_hermes_preserved(self, monkeypatch):
        """Hermes palette must remain unchanged (gold identity)."""
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        palette = product_palette()
        assert palette["primary"] == "#FFD700"
        assert palette["surface"] == "#1a1a2e"

    def test_products_contains_hermes_and_liaq(self):
        assert "hermes" in PRODUCTS
        assert "liaq" in PRODUCTS
        assert PRODUCTS["hermes"]["name"] == "Hermes Agent"
        assert PRODUCTS["hermes"]["icon"] == "☤"
        assert PRODUCTS["hermes"]["command"] == "hermes"
        assert PRODUCTS["liaq"]["name"] == "Liaq Runtime"
        assert PRODUCTS["liaq"]["icon"] == "𝕷"
        assert PRODUCTS["liaq"]["command"] == "liaq"


class TestProductIdentityLiaq:
    """Liaq identity when _LIAQ_COMMAND=1."""

    def test_is_liaq_true_with_env(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert is_liaq() is True

    def test_product_name_liaq_with_env(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert product_name() == "Liaq Runtime"

    def test_product_icon_liaq_with_env(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert product_icon() == "𝕷"

    def test_product_terminal_icon_liaq_with_env(self, monkeypatch):
        """Liaq terminal icon is the 𝕷 brand mark (single terminal cell)."""
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert product_terminal_icon() == "𝕷"

    def test_cli_cmd_liaq_with_env(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert cli_cmd() == "liaq"

    def test_active_product_liaq_with_env(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert active_product() is PRODUCTS["liaq"]

    def test_palette_liaq_arctic_blue(self, monkeypatch):
        """Liaq palette must use Arctic Blue tones, not Hermes gold."""
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        palette = product_palette()
        assert palette["primary"] == "#86B9FF"
        assert palette["surface"] == "#121722"
        assert palette["text"] == "#E6EDF5"
        assert palette["muted"] == "#8E9BAB"
        assert palette["border"] == "#2A3A4A"
        assert palette["success"] == "#6EE7B7"
        assert palette["warning"] == "#FBBF24"
        assert palette["error"] == "#F87171"
        assert palette["info"] == "#93C5FD"

    def test_terminal_logo_liaq(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        logo = product_terminal_logo()
        assert len(logo) == 5
        assert all(len(line) == 7 for line in logo)

    def test_terminal_logo_ascii_liaq(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        logo = product_terminal_logo_ascii()
        assert len(logo) == 5
        assert all(len(line) == 7 for line in logo)

    def test_logo_svg_liaq(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert product_logo_svg().endswith("logo.svg")

    def test_logo_svg_hermes(self, monkeypatch):
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        svg = product_logo_svg()
        assert svg.endswith(".svg")


class TestProductIdentitySwitching:
    """Identity must switch consistently when the environment changes."""

    def test_switch_from_hermes_to_liaq(self, monkeypatch):
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        assert is_liaq() is False
        assert product_name() == "Hermes Agent"
        assert product_palette()["primary"] == "#FFD700"

        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert is_liaq() is True
        assert product_name() == "Liaq Runtime"
        assert product_palette()["primary"] == "#86B9FF"
        assert cli_cmd() == "liaq"

    def test_switch_from_liaq_to_hermes(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert is_liaq() is True
        assert product_palette()["primary"] == "#86B9FF"

        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        assert is_liaq() is False
        assert product_name() == "Hermes Agent"
        assert product_palette()["primary"] == "#FFD700"
        assert cli_cmd() == "hermes"


class TestProductIdentityNoSideEffects:
    """The module must be import-safe with no initialization side effects."""

    def test_import_does_not_set_env(self, monkeypatch):
        """Importing the module must not set _LIAQ_COMMAND or modify os.environ."""
        before = dict(os.environ)
        import hermes_cli.product_identity  # noqa: F401
        after = dict(os.environ)
        assert before == after

    def test_no_cached_global_state(self, monkeypatch):
        """Each call reads the environment fresh; no module-level caching."""
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        assert is_liaq() is True
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        assert is_liaq() is False

    def test_active_product_returns_fresh_dict(self, monkeypatch):
        """active_product() returns the PRODUCTS entry (not a copy), consistent."""
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        result = active_product()
        assert result is PRODUCTS["liaq"]
        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        result = active_product()
        assert result is PRODUCTS["hermes"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
