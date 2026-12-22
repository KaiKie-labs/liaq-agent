import { cn } from '@/lib/utils'

// The Liaq wordmark, preserved exactly as the CLI renders it. One solid colour
// per row, top -> bottom (#86B9FF -> #5A6A7A), matching the Liaq terminal CLI
// skin's per-row paint. The six rows and every character are identical to the
// CLI banner (hermes_cli/skin_engine.py banner_logo).
const LIAQ_ROWS = [
  '██╗     ██╗ █████╗  ██████╗',
  '██║     ██║██╔══██╗██╔═══██╗',
  '██║     ██║███████║██║   ██║',
  '██║     ██║██╔══██║██║▄▄ ██║',
  '███████╗██║██║  ██║╚██████╔╝',
  '╚══════╝╚═╝╚═╝  ╚═╝ ╚══▀▀═╝',
] as const;

// Per-row colours from the Liaq CLI skin, top -> bottom.
const LIAQ_GRADIENT = ['#86B9FF', '#7DA9E4', '#7499CA', '#6C8AAF', '#637A95', '#5A6A7A'] as const;

interface LiaqLogoProps {
  className?: string;
  /** Font size in px for each row. */
  fontSize?: number;
}

export function LiaqLogo({ className, fontSize = 12 }: LiaqLogoProps) {
  return (
    <span
      className={cn('font-mono leading-none', className)}
      style={{
        display: 'inline-block',
        lineHeight: 1,
      }}
    >
      {LIAQ_ROWS.map((row, i) => (
        <span
          key={i}
          style={{
            color: LIAQ_GRADIENT[i],
            fontSize: `${fontSize}px`,
            display: 'block',
            lineHeight: 1,
          }}
        >
          {row}
        </span>
      ))}
    </span>
  );
}
