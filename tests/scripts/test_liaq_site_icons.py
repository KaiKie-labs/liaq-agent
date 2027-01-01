"""Liaq's docs and web icons are generated from Liaq artwork in the ``--source`` checkout."""

import io
import shutil
from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("resvg_py")

from PIL import Image, ImageChops

from scripts import generate_icons

REPO = Path(__file__).resolve().parents[2]
SITE = [t for t in generate_icons.TARGETS if t[0].startswith(("apps/docs/", "web/"))]


def test_every_site_icon_is_a_liaq_target() -> None:
    assert SITE
    assert [(rel, kind) for rel, kind, _ in SITE if not kind.startswith("liaq_")] == []


@pytest.mark.parametrize("rel", ["apps/docs/public/img/logo.png", "apps/docs/public/img/logo-dark.png"])
def test_committed_light_and_dark_logos_show_the_liaq_artwork(rel: str) -> None:
    _, kind, arg = next(t for t in SITE if t[0] == rel)
    art, _ = generate_icons.build_art(REPO)
    expected = Image.open(io.BytesIO(generate_icons.target_bytes(art, kind, arg))).convert("RGBA")
    committed = Image.open(REPO / rel).convert("RGBA")
    assert committed.size == expected.size
    # Per channel, alpha included: a transparent logo with matching colours must not pass.
    histogram = ImageChops.difference(committed, expected).histogram()
    mean = sum((i % 256) * count for i, count in enumerate(histogram)) / sum(histogram)
    assert mean < 3, f"{rel} differs from the generated Liaq artwork (mean {mean:.1f}/255)"


def test_artwork_comes_from_the_source_argument(tmp_path: Path) -> None:
    for rel in ("assets", "apps/desktop/public", "apps/desktop/assets"):
        if (REPO / rel).is_dir():
            shutil.copytree(REPO / rel, tmp_path / rel, dirs_exist_ok=True)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024">'
           '<rect width="1024" height="1024" fill="#ff0000"/></svg>')
    (tmp_path / generate_icons.LIAQ_MASTER).write_text(svg, encoding="utf-8")
    art = generate_icons.build_art(tmp_path)[0]

    assert generate_icons.target_bytes(art, "liaq_svg_copy", None) == svg.encode("utf-8")
    icon = Image.open(io.BytesIO(generate_icons.target_bytes(art, "liaq_png", 32))).convert("RGBA")
    assert icon.getpixel((16, 16)) == (255, 0, 0, 255)
