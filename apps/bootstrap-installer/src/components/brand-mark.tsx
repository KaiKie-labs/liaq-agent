import { cn } from '../lib/utils'

const assetPath = (path: string) => `${import.meta.env.BASE_URL}${path.replace(/^\/+/, '')}`

// Brand badge: the supplied Liaq artwork, served verbatim from
// public/liaq-logo.svg (the single source of truth for the mark).
export function BrandMark({ className, ...props }: React.ComponentProps<'span'>) {
  return (
    <span className={cn('inline-flex size-14 shrink-0 items-center justify-center', className)} {...props}>
      <img
        alt=""
        className="size-full object-contain"
        src={assetPath('liaq-logo.svg')}
        style={{ borderRadius: '22%' }}
      />
    </span>
  )
}
