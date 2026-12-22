import { cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import { LiaqLogo } from './liaq-logo'
import { LIAQ_LOGO_PATH, LIAQ_LOGO_STROKE, LIAQ_LOGO_VIEWBOX } from './liaq-logo-path'

afterEach(() => {
  cleanup()
})

describe('LiaqLogo', () => {
  it('renders the custom cursive-L vector path (not the ASCII wordmark)', () => {
    const { container } = render(<LiaqLogo />)

    const svg = container.querySelector('svg')
    expect(svg).not.toBeNull()
    expect(svg!.getAttribute('viewBox')).toBe(LIAQ_LOGO_VIEWBOX)

    const path = container.querySelector('path')
    expect(path).not.toBeNull()
    expect(path!.getAttribute('d')).toBe(LIAQ_LOGO_PATH)
    // Monoline stroke, currentColor (theme-aware), round caps/joins.
    expect(path!.getAttribute('stroke')).toBe('currentColor')
    expect(path!.getAttribute('stroke-width')).toBe(String(LIAQ_LOGO_STROKE))
    expect(path!.getAttribute('stroke-linecap')).toBe('round')
    expect(path!.getAttribute('stroke-linejoin')).toBe('round')
    expect(path!.getAttribute('fill')).toBe('none')
  })

  it('does not render the old ASCII wordmark or any Hermes branding', () => {
    const { container } = render(<LiaqLogo />)
    const text = container.textContent ?? ''

    expect(text).not.toContain('██')
    expect(text).not.toContain('Hermes')
    expect(container.querySelector('.brand-wing')).toBeNull()
    expect(container.querySelector('[aria-label="Hermes Agent"]')).toBeNull()
  })

  it('sizes to a pixel height when fontSize is provided, preserving aspect', () => {
    const { container } = render(<LiaqLogo fontSize={32} />)
    const svg = container.querySelector('svg')!

    expect(svg.style.height).toBe('32px')
    expect(svg.style.width).toBe('auto')
  })

  it('honours a sizing class when fontSize is omitted', () => {
    const { container } = render(<LiaqLogo className="h-16 w-16" />)
    const svg = container.querySelector('svg')!

    expect(svg.classList.contains('h-16')).toBe(true)
    expect(svg.classList.contains('w-16')).toBe(true)
  })
})