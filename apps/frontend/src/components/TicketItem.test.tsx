import { describe, it, expect } from 'vitest'
import { screen } from '@testing-library/react'
import TicketItem from './TicketItem'
import { renderWithProviders } from '../test/renderWithProviders'

describe('TicketItem', () => {
  it('links to /ticket/<id> and shows the date in a fixed format', () => {
    renderWithProviders(
      <TicketItem
        ticket={{
          id: 'abc-123',
          user: 'u1',
          product: 'iPad',
          description: 'x',
          status: 'open',
          createdAt: '2026-03-01T10:00:00Z',
          updatedAt: '2026-03-01T10:00:00Z',
        }}
      />,
    )
    expect(screen.getByRole('link', { name: 'View' })).toHaveAttribute('href', '/ticket/abc-123')
    // TZ is fixed to UTC in vite.config.ts
    expect(screen.getByText('3/1/2026, 10:00:00 AM')).toBeInTheDocument()
    expect(screen.getByText('open')).toHaveClass('status-open')
  })
})
