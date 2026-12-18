// The services call the relative /api paths with the Bearer token
import { describe, it, expect, vi } from 'vitest'
import axios from 'axios'
import ticketService from './tickets/ticketService'
import noteService from './notes/noteService'

vi.mock('axios')

const auth = { headers: { Authorization: 'Bearer tok' } }

describe('ticketService and noteService', () => {
  it('ticket calls', async () => {
    vi.mocked(axios.get).mockResolvedValue({ data: [] })
    vi.mocked(axios.post).mockResolvedValue({ data: {} })
    vi.mocked(axios.put).mockResolvedValue({ data: {} })

    await ticketService.getTickets('tok')
    expect(axios.get).toHaveBeenLastCalledWith('/api/tickets', auth)

    await ticketService.getTicket('abc', 'tok')
    expect(axios.get).toHaveBeenLastCalledWith('/api/tickets/abc', auth)

    await ticketService.createTicket({ product: 'iMac', description: 'x' }, 'tok')
    expect(axios.post).toHaveBeenLastCalledWith(
      '/api/tickets',
      { product: 'iMac', description: 'x' },
      auth,
    )

    await ticketService.closeTicket('abc', 'tok')
    expect(axios.put).toHaveBeenLastCalledWith('/api/tickets/abc', { status: 'closed' }, auth)
  })

  it('note calls', async () => {
    vi.mocked(axios.get).mockResolvedValue({ data: [] })
    vi.mocked(axios.post).mockResolvedValue({ data: {} })

    await noteService.getNotes('abc', 'tok')
    expect(axios.get).toHaveBeenLastCalledWith('/api/tickets/abc/notes', auth)

    await noteService.createNote('hello', 'abc', 'tok')
    expect(axios.post).toHaveBeenLastCalledWith('/api/tickets/abc/notes', { text: 'hello' }, auth)
  })
})
