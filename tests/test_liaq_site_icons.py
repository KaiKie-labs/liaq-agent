"""Liaq's docs and web icons are generated from Liaq artwork."""

from scripts.generate_icons import TARGETS


def test_docs_and_web_icons_are_drawn_from_the_liaq_artwork() -> None:
    """A regeneration must not put the upstream figure back on Liaq's sites."""
    site = [(rel, kind) for rel, kind, _ in TARGETS if rel.startswith(("apps/docs/", "web/"))]
    assert site
    assert [(rel, kind) for rel, kind in site if not kind.startswith("liaq_")] == []
