import { cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import { LiaqLogo } from './liaq-logo'

afterEach(() => {
  cleanup()
})

describe('LiaqLogo', () => {
  it('renders the supplied SVG asset (not the ASCII wordmark or a redrawn path)', () => {
    const { container } = render(<LiaqLogo />)

    const logo = container.querySelector('img')
    expect(logo).not.toBeNull()
    expect(logo!.getAttribute('src')).toBe('/liaq-logo.svg')
    expect(logo!.getAttribute('alt')).toBe('')
    expect(logo!.getAttribute('aria-hidden')).toBe('true')
    expect(logo!.style.borderRadius).toBe('22%')
    expect(container.querySelector('path')).toBeNull()
    expect(container.textContent ?? '').not.toContain('██')
  })

  it('sizes to a pixel size when fontSize is provided', () => {
    const { container } = render(<LiaqLogo fontSize={32} />)
    const logo = container.querySelector('img')!

    expect(logo.style.width).toBe('32px')
    expect(logo.style.height).toBe('32px')
  })

  it('honours a sizing class when fontSize is omitted', () => {
    const { container } = render(<LiaqLogo className="h-16 w-16" />)
    const logo = container.querySelector('img')!

    expect(logo.classList.contains('h-16')).toBe(true)
    expect(logo.classList.contains('w-16')).toBe(true)
  })
})
