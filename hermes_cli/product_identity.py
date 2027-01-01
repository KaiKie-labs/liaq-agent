"""Shared product identity for Hermes Agent and Liaq Runtime.

Single source of truth for product identity (name, icon, command, description,
terminal symbol, brand palette, logo asset). Intentionally lightweight:
standard library only at import time, no import-time side effects, no Hermes
runtime imports at import time (the font probe imports the command resolver lazily).
Identity (``_LIAQ_COMMAND``) is read fresh on every call with no caching; a bounded
memo caches only the font-capability probe used by :func:`liaq_glyph`.
"""

from __future__ import annotations

import os
import subprocess
from functools import lru_cache
from typing import Final

_LIAQ_COMMAND_ENV = "_LIAQ_COMMAND"

# Liaq brand mark glyph. U+1D577 (MATHEMATICAL BOLD FRAKTUR CAPITAL L, "𝕷") is the
# intended stylised L, but it is absent from most monospace fonts, so a terminal that
# lacks it renders a missing-glyph box (tofu). See liaq_glyph() below: we only emit
# U+1D577 when a monospace font provably covers it, otherwise a single-cell ASCII "L"
# so output never shows a tofu box and never breaks cell-width alignment.
LIAQ_GLYPH = "\U0001D577"
LIAQ_FALLBACK_GLYPH = "L"

_UNICODE_ON = {"unicode", "on", "1", "true", "yes", "fraktur"}
_ASCII_ONLY = {"ascii", "fallback", "off", "0", "false", "no", "plain"}


@lru_cache(maxsize=1)
def _mono_font_has_liaq_glyph() -> bool | None:
    """Best-effort probe: does any monospace font cover U+1D577?

    True/False when fontconfig can answer, None when it cannot (non-POSIX, missing
    ``fc-list``, or a failure). Callers treat None as "not confirmed" and fall back.
    """
    if os.name != "posix":
        return None
    try:
        from hermes_platform.resolver.core import locate_command

        fc_list = locate_command("fc-list").command
        if not fc_list:
            return None
        result = subprocess.run(
            [*fc_list, f":charset={ord(LIAQ_GLYPH):x}", "spacing=mono", "family"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=2,
            check=False,
        )
    except (ImportError, OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return bool(result.stdout.strip())


def liaq_glyph() -> str:
    """The Liaq brand mark for a terminal.

    Returns U+1D577 only when the environment confirms a monospace font has it (or
    ``LIAQ_TERMINAL_GLYPH=unicode`` forces it); otherwise returns the single-cell
    ASCII ``L``. This prevents missing-glyph boxes, width overflow and broken
    alignment on terminals/fonts without the glyph, while keeping the stylised mark
    where it is supported.
    """
    override = os.environ.get("LIAQ_TERMINAL_GLYPH", "").strip().lower()
    if override in _UNICODE_ON:
        return LIAQ_GLYPH
    if override in _ASCII_ONLY:
        return LIAQ_FALLBACK_GLYPH
    if _mono_font_has_liaq_glyph() is True:
        return LIAQ_GLYPH
    return LIAQ_FALLBACK_GLYPH

# Central product metadata, keyed by CLI command name.
# Hermes values are preserved exactly as they were before the Liaq redesign.
PRODUCTS: Final[dict[str, dict[str, str | dict[str, str]]]] = {
    "hermes": {
        "name": "Hermes Agent",
        "icon": "☤",
        "command": "hermes",
        "description": "Hermes Agent - AI assistant with tool-calling capabilities",
        "terminal_icon": "☤",
        "logo_svg": "apps/docs/content/en/reference/branding/liaq/logo-monochrome.svg",
        "palette": {
            "primary": "#FFD700",
            "secondary": "#FFBF00",
            "text": "#FFF8DC",
            "muted": "#B8860B",
            "surface": "#1a1a2e",
            "border": "#CD7F32",
            "success": "#4caf50",
            "warning": "#ffa726",
            "error": "#ef5350",
            "info": "#CD7F32",
        },
    },
    "liaq": {
        "name": "Liaq Runtime",
        # Liaq brand mark: mathematical bold fraktur capital L (U+1D577, "𝕷"). Single terminal
        # cell (east_asian_width N, wcwidth 1) so it stays predictable in aligned output.
        # ASCII fallback when a font cannot render it: plain "L".
        "icon": "𝕷",
        "command": "liaq",
        "description": "Liaq Runtime - AI assistant with tool-calling capabilities",
        # Terminal icon (single-character fallback used in banners/headers): the 𝕷 brand mark.
        "terminal_icon": "𝕷",
        # Hidden L logo SVG (Concept 1: "The Notch").
        "logo_svg": "apps/docs/content/en/reference/branding/liaq/logo.svg",
        # Terminal representation of the Hidden L mark (ASCII/box-drawing).
        "terminal_logo": [
            "███████",
            "███████",
            "█████  ",
            "█████  ",
            "███████",
        ],
        # ASCII fallback when box-drawing/block glyphs are unavailable.
        "terminal_logo_ascii": [
            "+++++++",
            "+++++++",
            "+++++  ",
            "+++++  ",
            "+++++++",
        ],
        # Arctic Blue palette (Palette B).
        "palette": {
            "primary": "#86B9FF",
            "secondary": "#A6C9F2",
            "tertiary": "#D7E5F7",
            "text": "#E6EDF5",
            "muted": "#8E9BAB",
            "surface": "#121722",
            "surface_elevated": "#192231",
            "border": "#2A3A4A",
            "success": "#6EE7B7",
            "warning": "#FBBF24",
            "error": "#F87171",
            "info": "#93C5FD",
        },
    },
}


def is_liaq() -> bool:
    """Return True when the active command is Liaq (``_LIAQ_COMMAND=1``)."""
    return os.environ.get(_LIAQ_COMMAND_ENV) == "1"


def active_product() -> dict:
    """Return the product metadata for the currently active command.

    Reads ``_LIAQ_COMMAND`` from the environment on every call; no caching.
    """
    return PRODUCTS["liaq"] if is_liaq() else PRODUCTS["hermes"]


def product_name() -> str:
    """Return the active product name."""
    return str(active_product()["name"])


def product_icon() -> str:
    """Return the active product icon.

    Liaq's 𝕷 is emitted only when the terminal font can render it; otherwise the
    single-cell ASCII fallback, so banners never show a tofu box.
    """
    icon = str(active_product()["icon"])
    return liaq_glyph() if is_liaq() and icon == LIAQ_GLYPH else icon


def product_terminal_icon() -> str:
    """Return the active product's terminal icon (single-character fallback).

    Same glyph resolution as :func:`product_icon` — the 𝕷 brand mark when the
    monospace font has it, else ASCII ``L``.
    """
    icon = str(active_product()["terminal_icon"])
    return liaq_glyph() if is_liaq() and icon == LIAQ_GLYPH else icon


def cli_cmd() -> str:
    """Return the active CLI command name."""
    return str(active_product()["command"])


def product_palette() -> dict[str, str]:
    """Return the active product's semantic color palette."""
    return dict(active_product()["palette"])


def product_terminal_logo() -> list[str]:
    """Return the active product's terminal logo art (block glyphs)."""
    return list(active_product()["terminal_logo"])


def product_terminal_logo_ascii() -> list[str]:
    """Return the ASCII fallback for the terminal logo art."""
    return list(active_product()["terminal_logo_ascii"])


def product_logo_svg() -> str:
    """Return the path to the active product's logo SVG asset."""
    return str(active_product()["logo_svg"])
