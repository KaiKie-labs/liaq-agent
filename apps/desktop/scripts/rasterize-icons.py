#!/usr/bin/env python3
"""Rasterize the Liaq SVG masters (written by generate-liaq-icons.mjs) into the
favicon/PWA/Apple-touch PNGs and favicon.ico served by the Webapp.

Run after generate-liaq-icons.mjs. Uses cairosvg (render) + Pillow (ICO assembly).
Requires: cairosvg, Pillow (both in the dev environment).
"""

import io
import os
import sys

import cairosvg
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(HERE, '..', 'public')
BUILD = os.path.join(HERE, '.icon-build')


def render(svg_name, size, base=PUBLIC):
    svg_path = os.path.join(base, svg_name)
    png = cairosvg.svg2png(url=svg_path, output_width=size, output_height=size)
    return Image.open(io.BytesIO(png)).convert('RGBA')


def save_png(img, name):
    out = os.path.join(PUBLIC, name)
    img.save(out, 'PNG')
    print(f'  {name}  {img.size[0]}x{img.size[1]}')


def main():
    # Browser-tab favicons (rounded tile).
    favicon_sizes = {16: 'favicon-16x16.png', 32: 'favicon-32x32.png', 48: 'favicon-48x48.png'}
    rendered = {}
    for size, name in favicon_sizes.items():
        rendered[size] = render('favicon.svg', size)
        save_png(rendered[size], name)

    # Multi-resolution ICO for legacy/OS use (16/32/48).
    ico_path = os.path.join(PUBLIC, 'favicon.ico')
    rendered[16].save(ico_path, format='ICO', sizes=[(16, 16), (32, 32), (48, 48)])
    print('  favicon.ico  16/32/48')

    # Apple touch icon (180, full-bleed; iOS masks it).
    save_png(render('apple-touch-icon.svg', 180, BUILD), 'apple-touch-icon.png')

    # PWA manifest icons.
    save_png(render('favicon.svg', 192), 'icon-192.png')
    save_png(render('favicon.svg', 512), 'icon-512.png')
    save_png(render('icon-maskable.svg', 512, BUILD), 'icon-maskable-512.png')

    print('done ->', os.path.normpath(PUBLIC))


if __name__ == '__main__':
    sys.exit(main())