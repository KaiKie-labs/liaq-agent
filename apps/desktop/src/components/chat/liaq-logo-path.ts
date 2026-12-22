// Single source of truth for the Liaq brand mark geometry.
//
// The mark is a custom-drawn cursive capital L, redrawn as a vector path — not a
// Unicode glyph (e.g. U+1D577 `𝕷`) and not a bitmap. Drawing it as a path keeps the
// silhouette identical on every platform, at every size, in light and dark themes.
//
// The path is a monoline stroke: a stem that enters at the top with a small entry
// flag, descends with a gentle lean, and sweeps right into a foot that ends in an
// upward flick. Stroke width and caps are applied by the consumer so the same path
// can be drawn hairline (app UI) or bold (tiny favicons) from one source.

export const LIAQ_LOGO_VIEWBOX = '0 0 100 100'

/** Monoline cursive-L path in a 100x100 box, optically centred (ink bbox ~x13-86, y7-94). */
export const LIAQ_LOGO_PATH =
  'M 20 14 C 25 15 28 20 29 27 C 31 44 32 62 33 75 C 34 83 42 87 54 87 L 71 86 C 77 86 80 82 79 76'

/** Default monoline weight (viewBox units). Favicons may opt into a heavier weight. */
export const LIAQ_LOGO_STROKE = 14