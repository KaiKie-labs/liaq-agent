import { LiaqLogo } from '@/components/chat/liaq-logo'
import { cn } from '@/lib/utils'

// Brand badge: the supplied Liaq artwork, sized to its container. It is served
// verbatim from public/liaq-logo.svg, so every BrandMark instance is the same
// asset as the favicon, PWA and desktop icons.
export function BrandMark({ className, ...props }: React.ComponentProps<'span'>) {
  return (
    <span className={cn('inline-flex shrink-0 items-center justify-center', className)} {...props}>
      <LiaqLogo className="h-full w-full" />
    </span>
  );
}
