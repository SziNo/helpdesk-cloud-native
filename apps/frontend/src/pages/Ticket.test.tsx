// Ticket page: closing works right after a reload (old bug 6, on the page level)
import { describe, it, expect, vi } from 'vitest'
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import Ticket from './Ticket'
import ticketService from '../features/tickets/ticketService'
import noteService from '../features/notes/noteService'
import { renderWithProviders, testUser } from '../test/renderWithProviders'
import type { Ticket as TicketType } from '../types/api'

vi.mock('../features/tickets/ticketService')
vi.mock('../features/notes/noteService')

const ticket: TicketType = {
  id: '0193b6a1-0000-7000-8000-0000000000aa',
  user: testUser.id,
  product: 'iMac',
  description: 'Screen flickers',
  status: 'new',
  createdAt: '2026-03-01T10:00:00Z',
  updatedAt: '2026-03-01T10:00:00Z',
}

describe('Ticket page', () => {
  it('after a reload (no ticket list loaded) closing shows a toast and goes to /tickets', async () => {
    vi.mocked(ticketService.getTicket).mockResolvedValue(ticket)
    vi.mocked(noteService.getNotes).mockResolvedValue([])
    vi.mocked(ticketService.closeTicket).mockResolvedValue({ ...ticket, status: 'closed' })

    const user = userEvent.setup()
    const { store } = renderWithProviders(<Ticket />, {
      route: `/ticket/${ticket.id}`,
      path: '/ticket/:ticketId',
      // Like after F5: logged in, but the ticket list is not loaded (null)
      preloadedState: { auth: { user: testUser, isLoading: false } },
    })

    expect(await screen.findByText(`Ticket ID: ${ticket.id}`)).toBeInTheDocument()
    expect(ticketService.getTicket).toHaveBeenCalledWith(ticket.id, testUser.token)

    await user.click(screen.getByRole('button', { name: 'Close Ticket' }))

    expect(await screen.findByText('Ticket Closed')).toBeInTheDocument()
    expect(screen.getByText('other page')).toBeInTheDocument()
    expect(store.getState().tickets.ticket?.status).toBe('closed')
  })

  it('shows the error of the backend when the ticket cannot be loaded', async () => {
    vi.mocked(ticketService.getTicket).mockRejectedValue({
      response: { data: { message: 'Ticket not found' } },
    })
    vi.mocked(noteService.getNotes).mockResolvedValue([])

    renderWithProviders(<Ticket />, {
      route: '/ticket/someone-elses',
      path: '/ticket/:ticketId',
      preloadedState: { auth: { user: testUser, isLoading: false } },
    })

    expect(await screen.findByText('Ticket not found')).toBeInTheDocument()
  })
})
