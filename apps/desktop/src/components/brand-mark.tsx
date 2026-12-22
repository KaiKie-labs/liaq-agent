import { LiaqLogo } from '@/components/chat/liaq-logo'
import { cn } from '@/lib/utils'

// Brand badge: the Liaq cursive-L mark, sized to its container and theme-aware via
// currentColor so it stays legible on light and dark surfaces. Replaces the legacy
// Nous girl mark as the app's own brand mark.
export function BrandMark({ className, ...props }: React.ComponentProps<'span'>) {
  return (
    <span className={cn('inline-flex shrink-0 items-center justify-center', className)} {...props}>
      <LiaqLogo className="h-full w-full" />
    </span>
  );
}
