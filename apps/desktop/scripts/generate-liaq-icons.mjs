// Copies the supplied Liaq artwork (public/liaq-logo.svg, the single source of
// truth) into the SVG masters used by rasterize-icons.py.
//
//   node apps/desktop/scripts/generate-liaq-icons.mjs     # writes SVG masters
//   python3 apps/desktop/scripts/rasterize-icons.py       # writes PNGs + favicon.ico
//
// The artwork is used verbatim: no recolour, tile, scaling or decoration is
// added. The white ground travels with it, so the mark keeps its exact
// appearance on light and dark surfaces.

import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const publicDir = resolve(here, '../public')
const buildDir = resolve(here, '.icon-build') // intermediate SVG masters (not shipped)
const master = join(publicDir, 'liaq-logo.svg')

mkdirSync(publicDir, { recursive: true })
mkdirSync(buildDir, { recursive: true })

// Favicon and PWA icons use the artwork itself on a consistent squircle
// (22% radius), so the tab icon is not a sharp square. The mark paths are
// untouched; the clip only rounds the artwork's own white ground.
const SURFACE_RADIUS = 0.22
const roundedFavicon = (svg) => {
  const open = svg.indexOf('>', svg.indexOf('<svg')) + 1
  const close = svg.lastIndexOf('</svg>')
  const inner = svg.slice(open, close)
  const tag = svg.slice(0, open)
  const radius = Math.round(1024 * SURFACE_RADIUS)
  return (
    `${tag}\n` +
    `  <defs><clipPath id="liaq-surface"><rect width="1024" height="1024" rx="${radius}" ry="${radius}"/></clipPath></defs>\n` +
    `  <g clip-path="url(#liaq-surface)">${inner}  </g>\n` +
    `</svg>\n`
  )
}

// The favicon is a rounded presentation of the same artwork; the master stays exact.
writeFileSync(join(publicDir, 'favicon.svg'), roundedFavicon(readFileSync(master, 'utf8')))
// Apple touch and maskable masters are build intermediates; both are the full
// artwork so the platform can apply its own mask (no double rounding).
copyFileSync(master, join(buildDir, 'apple-touch-icon.svg'))
copyFileSync(master, join(buildDir, 'icon-maskable.svg'))

console.log('copied the Liaq artwork masters to', publicDir, 'and', buildDir)