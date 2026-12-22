import { cn } from "@/lib/utils";

// The Liaq wordmark, preserved exactly as supplied artwork. Rendered with the
// exact per-row gradient from the Liaq terminal CLI skin (banner_title #86B9FF
// -> banner_dim #5A6A7A): one solid colour per row, matching the CLI's paint.
const LIAQ_ROWS = [
  "██╗     ██╗ █████╗  ██████╗",
  "██║     ██║██╔══██╗██╔═══██╗",
  "██║     ██║███████║██║   ██║",
  "██║     ██║██╔══██║██║▄▄ ██║",
  "███████╗██║██║  ██║╚██████╔╝",
  "╚══════╝╚═╝╚═╝  ╚═╝ ╚══▀▀═╝",
] as const;

// Per-row colours from the Liaq CLI skin, top -> bottom.
const LIAQ_GRADIENT = [
  "#86B9FF",
  "#7DA9E4",
  "#7499CA",
  "#6C8AAF",
  "#637A95",
  "#5A6A7A",
] as const;

interface LiaqLogoProps {
  className?: string;
  /** Font size in px for each row. Default small enough for the sidebar header. */
  fontSize?: number;
}

export function LiaqLogo({ className, fontSize = 11 }: LiaqLogoProps) {
  return (
    <span
      className={cn(
        "font-mono leading-none text-[10px]",
        className,
      )}
      style={{
        display: "inline-block",
        lineHeight: 1,
      }}
    >
      {LIAQ_ROWS.map((row, i) => (
        <span
          key={i}
          style={{
            color: LIAQ_GRADIENT[i],
            fontSize: `${fontSize}px`,
            display: "block",
            lineHeight: 1,
          }}
        >
          {row}
        </span>
      ))}
    </span>
  );
}
