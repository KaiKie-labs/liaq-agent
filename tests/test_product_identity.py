"""Tests for the shared product identity module.

Verifies that hermes_cli.product_identity is a single, consistent source of
truth for product identity (name, icon, command, description, terminal icon,
palette, terminal logo, logo SVG) for both Hermes Agent and Liaq Runtime,
with no import-time side effects.
"""

import os

import pytest
import wcwidth

import hermes_cli.product_identity as pi
from hermes_cli.product_identity import (
    LIAQ_FALLBACK_GLYPH,
    LIAQ_GLYPH,
    PRODUCTS,
    active_product,
    cli_cmd,
    is_liaq,
    liaq_glyph,
    product_icon,
    product_name,
    product_palette,
    product_terminal_icon,
    product_terminal_logo,
    product_terminal_logo_ascii,
    product_logo_svg,
)


def _patch_font(monkeypatch, covers: bool):
    """Simulate a monospace font that (does/doesn't) cover U+1D577."""
    monkeypatch.setattr(pi, "_mono_font_has_liaq_glyph", lambda: covers)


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
        _patch_font(monkeypatch, True)  # a monospace font with U+1D577
        assert product_icon() == "𝕷"

    def test_product_terminal_icon_liaq_with_env(self, monkeypatch):
        """Liaq terminal icon is the 𝕷 brand mark (single terminal cell)."""
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        _patch_font(monkeypatch, True)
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
        import hermes_cli.product_identity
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


class TestLiaqGlyphResolution:
    """The 𝕷 mark must never tofu: 𝕷 only when a monospace font has it, else ASCII "L"."""

    def test_liaq_glyph_uses_unicode_when_font_supports(self, monkeypatch):
        monkeypatch.delenv("LIAQ_TERMINAL_GLYPH", raising=False)
        _patch_font(monkeypatch, True)
        glyph = liaq_glyph()
        assert glyph == LIAQ_GLYPH
        assert len(glyph) == 1
        assert wcwidth.wcwidth(glyph) == 1

    def test_liaq_glyph_falls_back_when_font_lacks_it(self, monkeypatch):
        monkeypatch.delenv("LIAQ_TERMINAL_GLYPH", raising=False)
        _patch_font(monkeypatch, False)
        glyph = liaq_glyph()
        assert glyph == LIAQ_FALLBACK_GLYPH == "L"
        assert len(glyph) == 1
        assert wcwidth.wcwidth(glyph) == 1

    def test_liaq_glyph_unknown_font_falls_back(self, monkeypatch):
        monkeypatch.delenv("LIAQ_TERMINAL_GLYPH", raising=False)
        _patch_font(monkeypatch, None)  # cannot confirm -> safe fallback
        assert liaq_glyph() == LIAQ_FALLBACK_GLYPH

    def test_liaq_glyph_env_override_unicode(self, monkeypatch):
        monkeypatch.setenv("LIAQ_TERMINAL_GLYPH", "unicode")
        _patch_font(monkeypatch, False)  # override wins even if font lacks it
        assert liaq_glyph() == LIAQ_GLYPH

    def test_liaq_glyph_env_override_ascii(self, monkeypatch):
        monkeypatch.setenv("LIAQ_TERMINAL_GLYPH", "ascii")
        _patch_font(monkeypatch, True)  # override wins even if font has it
        assert liaq_glyph() == LIAQ_FALLBACK_GLYPH

    def test_product_icon_liaq_fallback(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        monkeypatch.delenv("LIAQ_TERMINAL_GLYPH", raising=False)
        _patch_font(monkeypatch, False)
        assert product_icon() == LIAQ_FALLBACK_GLYPH

    def test_product_terminal_icon_liaq_fallback(self, monkeypatch):
        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        monkeypatch.delenv("LIAQ_TERMINAL_GLYPH", raising=False)
        _patch_font(monkeypatch, False)
        assert product_terminal_icon() == LIAQ_FALLBACK_GLYPH

    def test_branding_response_label_resolves_glyph(self, monkeypatch):
        """The liaq skin's response_label (" 𝕷 Liaq ") resolves to a renderable glyph."""
        from hermes_cli.skin_engine import load_skin

        monkeypatch.setenv("_LIAQ_COMMAND", "1")
        monkeypatch.delenv("LIAQ_TERMINAL_GLYPH", raising=False)

        _patch_font(monkeypatch, True)
        assert load_skin("liaq").get_branding("response_label") == " 𝕷 Liaq "

        _patch_font(monkeypatch, False)
        resolved = load_skin("liaq").get_branding("response_label")
        assert resolved == " L Liaq "
        assert LIAQ_GLYPH not in resolved

    def test_hermes_branding_is_untouched(self, monkeypatch):
        """Hermes branding (☤) must never be rewritten by the Liaq glyph logic."""
        from hermes_cli.skin_engine import load_skin

        monkeypatch.delenv("_LIAQ_COMMAND", raising=False)
        monkeypatch.delenv("LIAQ_TERMINAL_GLYPH", raising=False)
        assert load_skin("default").get_branding("response_label") == " ☤ Hermes "


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
