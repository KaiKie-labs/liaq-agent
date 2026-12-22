import { cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import { LiaqLogo } from './liaq-logo'

/** Character-exact Liaq CLI banner, per the task spec and hermes_cli/skin_engine.py banner_logo. */
const LIAQ_ROWS = [
  '██╗     ██╗ █████╗  ██████╗',
  '██║     ██║██╔══██╗██╔═══██╗',
  '██║     ██║███████║██║   ██║',
  '██║     ██║██╔══██║██║▄▄ ██║',
  '███████╗██║██║  ██║╚██████╔╝',
  '╚══════╝╚═╝╚═╝  ╚═╝ ╚══▀▀═╝',
] as const;

/** Per-row colours from the Liaq CLI skin, top -> bottom. */
const LIAQ_GRADIENT = ['#86B9FF', '#7DA9E4', '#7499CA', '#6C8AAF', '#637A95', '#5A6A7A'] as const;

afterEach(() => {
  cleanup()
})

describe('LiaqLogo', () => {
  it('renders the exact six-line Liaq CLI banner', () => {
    const { container } = render(<LiaqLogo />)

    const rows = Array.from(container.querySelectorAll('span > span')).map(
      node => node.textContent ?? ''
    )

    expect(rows).toEqual(LIAQ_ROWS)
    expect(rows).toHaveLength(6)
  })

  it('applies the CLI per-row gradient colour top -> bottom', () => {
    const { container } = render(<LiaqLogo fontSize={12} />)

    const rows = container.querySelectorAll('span > span')
    expect(rows).toHaveLength(6)

    rows.forEach((node, index) => {
      expect(node.style.color).toBe(LIAQ_GRADIENT[index])
      expect(node.style.display).toBe('block')
    })
  })

  it('does not render the Hermes wing or any Hermes product name', () => {
    const { container } = render(<LiaqLogo />)

    expect(container.textContent).not.toContain('Hermes')
    expect(container.querySelector('.brand-wing')).toBeNull()
    expect(container.querySelector('[aria-label="Hermes Agent"]')).toBeNull()
  })
})
