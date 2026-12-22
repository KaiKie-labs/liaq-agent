import { LiaqLogo } from '@/components/chat/liaq-logo'
import { cn } from '@/lib/utils'

// Brand badge: the Liaq wordmark rendered with the CLI's per-row gradient,
// theme-aware so it stays legible on light and dark surfaces. Replaces the
// packaged Nous girl mark (nous-girl.png / nous-girl-dark.png) as the app's
// own brand mark. Default size-14.
export function BrandMark({ className, ...props }: React.ComponentProps<'span'>) {
  return (
    <span className={cn('inline-flex shrink-0 items-center justify-center', className)} {...props}>
      <LiaqLogo fontSize={10} />
    </span>
  );
}
