import { cn } from '@/lib/utils'

import { LIAQ_LOGO_PATH, LIAQ_LOGO_STROKE, LIAQ_LOGO_VIEWBOX } from './liaq-logo-path'

// The Liaq brand mark: a custom-drawn cursive L rendered as a vector stroke. It is
// not the old ASCII "LIAQ" wordmark and not the Unicode `𝕷` glyph (which is missing
// from common monospace fonts and tofues in terminals). The geometry lives in
// liaq-logo-path.ts and is shared with the favicon and desktop icons.
//
// The mark uses `currentColor`, so it inherits the surrounding text colour and stays
// legible on both light and dark surfaces without a second asset.

interface LiaqLogoProps {
  className?: string;
  /** Optional pixel height. When omitted the mark sizes to its container via className. */
  fontSize?: number;
}

export function LiaqLogo({ className, fontSize }: LiaqLogoProps) {
  return (
    <svg
      aria-hidden="true"
      className={cn('block', className)}
      focusable="false"
      preserveAspectRatio="xMidYMid meet"
      style={fontSize != null ? { height: fontSize, width: 'auto' } : undefined}
      viewBox={LIAQ_LOGO_VIEWBOX}
    >
      <path
        d={LIAQ_LOGO_PATH}
        fill="none"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={LIAQ_LOGO_STROKE}
      />
    </svg>
  )
}