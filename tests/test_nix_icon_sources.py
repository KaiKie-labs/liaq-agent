"""The Nix icon derivation only sees files listed in its fileset (nix/icons.nix)."""

from pathlib import Path

from scripts.generate_icons import LIAQ_MASTER, TARGETS

REPO = Path(__file__).resolve().parents[1]


def test_nix_icon_fileset_includes_the_artwork_the_generator_reads() -> None:
    source = LIAQ_MASTER.relative_to(REPO).as_posix()
    listed = [line.strip() for line in (REPO / "nix/icons.nix").read_text(encoding="utf-8").splitlines()]
    assert f"../{source}" in listed


def test_docs_and_web_icons_are_drawn_from_the_liaq_artwork() -> None:
    """A regeneration must not put the upstream figure back on Liaq's sites."""
    site = [(rel, kind) for rel, kind, _ in TARGETS if rel.startswith(("apps/docs/", "web/"))]
    assert site
    assert [(rel, kind) for rel, kind in site if not kind.startswith("liaq_")] == []
