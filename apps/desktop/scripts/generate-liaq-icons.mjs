// Regenerates the Liaq favicon / PWA / Apple-touch assets from the single source of
// truth for the mark geometry (src/components/chat/liaq-logo-path.ts).
//
//   node apps/desktop/scripts/generate-liaq-icons.mjs     # writes SVG masters to public/
//   python3 apps/desktop/scripts/rasterize-icons.py       # writes PNGs + favicon.ico
//
// The mark is the same custom cursive L everywhere. The favicon composition is a
// solid navy tile (Liaq surface #121722) with the mark in Arctic Blue (#86B9FF) —
// high contrast, legible at 16px, no gradient, no noise. No gradient, no decoration.

import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { LIAQ_LOGO_PATH, LIAQ_LOGO_STROKE, LIAQ_LOGO_VIEWBOX } from '../src/components/chat/liaq-logo-path.ts'

const here = dirname(fileURLToPath(import.meta.url))
const publicDir = resolve(here, '../public')
const buildDir = resolve(here, '.icon-build') // intermediate SVG masters (not shipped)

// Liaq brand palette (from hermes_cli/product_identity.py / skin_engine).
const SURFACE = '#121722' // deep navy tile
const MARK = '#86B9FF' // Arctic Blue primary
const MARK_DARK = '#121722' // master mark on transparent (light backgrounds)

const STROKE = LIAQ_LOGO_STROKE // same monoline weight as the app
const CAP = 'stroke-linecap="round" stroke-linejoin="round"'

const svg = (body) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${LIAQ_LOGO_VIEWBOX}" width="100" height="100">${body}</svg>\n`

// Master mark: the L alone on transparent, navy, for light contexts / reference.
const logoSvg = svg(`  <path d="${LIAQ_LOGO_PATH}" fill="none" stroke="${MARK_DARK}" stroke-width="${STROKE}" ${CAP}/>\n`)

// Favicon: rounded navy tile, Arctic Blue L. Rounded tile reads as an app mark at
// tiny sizes; browsers mask/round as needed.
const faviconSvg = svg(
  `  <rect width="100" height="100" rx="22" fill="${SURFACE}"/>\n` +
    `  <path d="${LIAQ_LOGO_PATH}" fill="none" stroke="${MARK}" stroke-width="${STROKE}" ${CAP}/>\n`
)

// Apple touch: full-bleed navy square (iOS applies its own mask), Arctic Blue L.
const appleTouchSvg = svg(
  `  <rect width="100" height="100" fill="${SURFACE}"/>\n` +
    `  <path d="${LIAQ_LOGO_PATH}" fill="none" stroke="${MARK}" stroke-width="${STROKE}" ${CAP}/>\n`
)

// Maskable PWA: full-bleed navy with the mark inside the 80% safe zone (OS masks edges).
const maskableSvg = svg(
  `  <rect width="100" height="100" fill="${SURFACE}"/>\n` +
    `  <g transform="translate(50 50) scale(0.62) translate(-50 -50)">\n` +
    `    <path d="${LIAQ_LOGO_PATH}" fill="none" stroke="${MARK}" stroke-width="${STROKE}" ${CAP}/>\n` +
    `  </g>\n`
)

mkdirSync(publicDir, { recursive: true })
mkdirSync(buildDir, { recursive: true })
// Served/master SVGs live in public/; the Apple-touch/maskable sources are build
// intermediates kept out of the shipped webapp.
writeFileSync(join(publicDir, 'liaq-logo.svg'), logoSvg)
writeFileSync(join(publicDir, 'favicon.svg'), faviconSvg)
writeFileSync(join(buildDir, 'apple-touch-icon.svg'), appleTouchSvg)
writeFileSync(join(buildDir, 'icon-maskable.svg'), maskableSvg)

console.log('wrote SVG masters to', publicDir, 'intermediates to', buildDir)