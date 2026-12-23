import { cn } from '@/lib/utils'

// The Liaq brand mark: the supplied 1024 artwork, served verbatim from
// public/liaq-logo.svg. It is the single source of truth for the mark; the
// raster icons and favicons are generated from that same file.
//
// The artwork is self-contained (white ground, black mark) so it reads on both
// light and dark surfaces without a second asset or a colour override.
// The white ground is the artwork's own surface; it is presented in a
// consistent squircle (22% radius) so the mark never appears as a sharp square.

const SURFACE_RADIUS = '22%'

interface LiaqLogoProps {
  className?: string;
  /** Optional pixel size. When omitted the mark sizes to its container via className. */
  fontSize?: number;
}

export function LiaqLogo({ className, fontSize }: LiaqLogoProps) {
  return (
    <img
      alt=""
      aria-hidden="true"
      className={cn('block h-auto w-auto select-none', className)}
      draggable={false}
      src="/liaq-logo.svg"
      style={{
        ...(fontSize != null ? { width: fontSize, height: fontSize } : null),
        borderRadius: SURFACE_RADIUS,
      }}
    />
  )
}