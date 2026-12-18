// ticketSlice reducer tests (with the "close after reload" regression)
import { describe, it, expect } from 'vitest'
import reducer, { closeTicket, getTickets, getTicket, type TicketState } from './ticketSlice'
import type { Ticket } from '../../types/api'

const ticket = (id: string, product: Ticket['product'], status: Ticket['status']): Ticket => ({
  id,
  user: 'u1',
  product,
  description: 'x',
  status,
  createdAt: '2026-01-01T00:00:00Z',
  updatedAt: '2026-01-01T00:00:00Z',
})

const closed = ticket('1', 'iPhone', 'closed')
// A fulfilled thunk action: (payload, requestId, arg)
const closeFulfilled = closeTicket.fulfilled(closed, 'req-1', '1')

describe('ticketSlice', () => {
  it('starts with no list and no ticket', () => {
    expect(reducer(undefined, { type: '@@INIT' })).toEqual({ tickets: null, ticket: null })
  })

  // Regression: after F5 on /ticket/:id the list was still null, and the
  // closeTicket.fulfilled reducer threw a TypeError (README, old bug 6)
  it('closeTicket.fulfilled with a null list does not throw and updates the ticket', () => {
    const state: TicketState = { tickets: null, ticket: { ...closed, status: 'new' } }
    let next: TicketState | undefined
    expect(() => {
      next = reducer(state, closeFulfilled)
    }).not.toThrow()
    expect(next?.ticket).toEqual(closed)
    expect(next?.tickets).toBeNull()
  })

  it('closeTicket.fulfilled with a loaded list replaces only the closed ticket', () => {
    const other = ticket('2', 'iPad', 'new')
    const third = ticket('3', 'iMac', 'open')
    const state: TicketState = { tickets: [{ ...closed, status: 'new' }, other, third], ticket: null }
    const next = reducer(state, closeFulfilled)
    expect(next.tickets).toEqual([closed, other, third])
    // The other items keep their reference
    expect(next.tickets?.[1]).toBe(other)
    expect(next.tickets?.[2]).toBe(third)
  })

  it('getTickets.pending clears the single ticket', () => {
    const next = reducer({ tickets: null, ticket: closed }, getTickets.pending('req-2'))
    expect(next.ticket).toBeNull()
  })

  it('getTickets.fulfilled and getTicket.fulfilled set the state', () => {
    let next = reducer(undefined, getTickets.fulfilled([closed], 'req-3'))
    expect(next.tickets).toEqual([closed])
    next = reducer(next, getTicket.fulfilled(closed, 'req-4', '1'))
    expect(next.ticket).toEqual(closed)
  })
})
