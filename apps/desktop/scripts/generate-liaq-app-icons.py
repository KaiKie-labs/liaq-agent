#!/usr/bin/env python3
"""Regenerate the Liaq desktop application icons (Linux/Windows/macOS) from the new
custom cursive-L mark. The path is read from the generated master
``public/liaq-logo.svg`` (itself derived from the single source
``src/components/chat/liaq-logo-path.ts``), so the geometry stays in sync.

Outputs (all in apps/desktop/assets/):
  icon.png / icon-dark.png            1024 app icons (navy / light tile)
  icon.ico / icon-dark.ico            multi-size Windows icons (16..256)
  icon.icns                           legacy macOS icon (PNG entries)
  icon.icon/Assets/{art-light,art-dark,mono}.png   Icon Composer (macOS 26) layers

Run after generate-liaq-icons.mjs (which writes the SVG masters). Requires cairosvg + Pillow.
"""

import io
import os
import re
import struct
import sys

import cairosvg
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, '..', 'assets')
PUBLIC = os.path.join(HERE, '..', 'public')

SURFACE = '#121722'      # Liaq navy (surface)
MARK = '#86B9FF'         # Arctic Blue primary
LIGHT_BG = '#FFFFFF'     # light tile
DARK_MARK = '#121722'    # navy mark on light

STROKE = 14
CAP = 'stroke-linecap="round" stroke-linejoin="round"'


def read_mark_path():
    svg = open(os.path.join(PUBLIC, 'liaq-logo.svg'), encoding='utf-8').read()
    m = re.search(r'd="([^"]+)"', svg)
    if not m:
        raise SystemExit('could not find path in public/liaq-logo.svg')
    return m.group(1)


def compose_svg(path, bg, mark_color, size=100):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="{size}" height="{size}">'
        f'<rect width="100" height="100" fill="{bg}"/>'
        f'<path d="{path}" fill="none" stroke="{mark_color}" stroke-width="{STROKE}" {CAP}/>'
        f'</svg>'
    )


def render(svg, size):
    png = cairosvg.svg2png(bytestring=svg.encode('utf-8'), output_width=size, output_height=size)
    return Image.open(io.BytesIO(png)).convert('RGBA')


def save_png(img, name):
    out = os.path.join(ASSETS, name)
    img.save(out, 'PNG')
    print(f'  {name}  {img.size[0]}x{img.size[1]}')


def save_ico(comp_svgs, sizes, name):
    """Build a multi-size ICO with PNG frames (Vista+ / all modern browsers)."""
    frames = []
    for s in sizes:
        png = cairosvg.svg2png(bytestring=comp_svgs.encode('utf-8'),
                              output_width=s, output_height=s)
        frames.append((s, png))

    header = struct.pack('<HHH', 0, 1, len(frames))  # reserved, type=1 ICO, count
    offset = 6 + 16 * len(frames)
    entries = b''
    blobs = b''
    for s, png in frames:
        dim = 0 if s >= 256 else s  # 0 means 256 in ICO directories
        entries += struct.pack('<BBBBHHII', dim, dim, 0, 0, 1, 32, len(png), offset + len(blobs))
        blobs += png
    open(os.path.join(ASSETS, name), 'wb').write(header + entries + blobs)
    print(f'  {name}  {",".join(map(str, sizes))}  ({len(header+entries+blobs)} bytes)')


def build_icn(comp_svg, out_name):
    """Assemble a valid .icns with PNG entries across standard sizes."""
    sizes = [
        (b'icp4', 16), (b'icp5', 32), (b'icp6', 64),
        (b'ic07', 128), (b'ic08', 256), (b'ic09', 512), (b'ic10', 1024),
        (b'ic11', 64), (b'ic12', 128), (b'ic13', 512), (b'ic14', 1024),
    ]
    entries = []
    for typ, size in sizes:
        png = cairosvg.svg2png(bytestring=comp_svg.encode('utf-8'), output_width=size, output_height=size)
        entries.append(typ + struct.pack('>I', len(png) + 8) + png)
    blob = b'icns' + struct.pack('>I', 8 + sum(len(e) for e in entries)) + b''.join(entries)
    out = os.path.join(ASSETS, out_name)
    open(out, 'wb').write(blob)
    print(f'  {out_name}  {len(blob)} bytes  ({len(sizes)} sizes)')


def main():
    path = read_mark_path()
    navy = compose_svg(path, SURFACE, MARK)         # navy tile, Arctic Blue mark
    light = compose_svg(path, LIGHT_BG, DARK_MARK)   # light tile, navy mark

    print('desktop app icons:')
    save_png(render(navy, 1024), 'icon.png')
    save_png(render(light, 1024), 'icon-dark.png')
    save_png(render(navy, 1024), 'icon-mac.png')  # macOS dock fallback (electron/main.ts)
    save_ico(navy, [16, 32, 48, 64, 128, 256], 'icon.ico')
    save_ico(light, [16, 32, 48, 64, 128, 256], 'icon-dark.ico')

    print('macOS:')
    build_icn(navy, 'icon.icns')

    # Icon Composer (macOS 26) layers — coherent light / dark / mono set.
    assets = os.path.join(ASSETS, 'icon.icon', 'Assets')
    os.makedirs(assets, exist_ok=True)
    save_png(render(light, 1024), os.path.join(assets, 'art-light.png'))
    save_png(render(navy, 1024), os.path.join(assets, 'art-dark.png'))
    # mono: transparent background, single-colour mark (for the glass/mono layer)
    mono = compose_svg(path, 'none', DARK_MARK)
    save_png(render(mono, 1024), os.path.join(assets, 'mono.png'))
    print('done ->', os.path.normpath(ASSETS))


if __name__ == '__main__':
    sys.exit(main())