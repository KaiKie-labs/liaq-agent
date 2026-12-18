"""Shared product identity for Hermes Agent and Liaq Runtime.

Single source of truth for product identity (name, icon, command, description,
terminal symbol, brand palette, logo asset). Intentionally lightweight:
standard library only, no import-time side effects, no Hermes runtime imports,
no cached global state. Identity detection reads ``_LIAQ_COMMAND`` from the
current environment on every call.
"""

from __future__ import annotations

import os
from typing import Final

_LIAQ_COMMAND_ENV = "_LIAQ_COMMAND"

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
    """Return the active product icon."""
    return str(active_product()["icon"])


def product_terminal_icon() -> str:
    """Return the active product's terminal icon (single-character fallback)."""
    return str(active_product()["terminal_icon"])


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
