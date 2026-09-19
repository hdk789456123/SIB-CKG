import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Button } from '@/components/ui/button'

describe('Button', () => {
  it('renders default variant classes by default', () => {
    render(<Button>默认按钮</Button>)

    const button = screen.getByRole('button', { name: '默认按钮' })
    expect(button).toHaveClass('bg-[var(--brand-600)]')
    expect(button).toHaveClass('text-white')
  })

  it('renders ghost variant classes when variant is ghost', () => {
    render(<Button variant="ghost">幽灵按钮</Button>)

    const button = screen.getByRole('button', { name: '幽灵按钮' })
    expect(button).toHaveClass('text-[var(--text-secondary)]')
    expect(button).toHaveClass('hover:bg-[var(--surface-muted)]')
  })
})
