// noteSlice reducer tests
import { describe, it, expect } from 'vitest'
import reducer, { createNote, getNotes, type NoteState } from './noteSlice'
import type { Note } from '../../types/api'

const makeNote = (id: string, text: string): Note => ({
  id,
  user: 'u1',
  ticket: '1',
  text,
  isStaff: false,
  createdAt: '2026-01-01T00:00:00Z',
  updatedAt: '2026-01-01T00:00:00Z',
})

const note = makeNote('n1', 'A restart did not help')
const createFulfilled = createNote.fulfilled(note, 'req-1', { noteText: note.text, ticketId: '1' })

describe('noteSlice', () => {
  // Regression: if loading the notes failed (notes === null), the push in
  // createNote.fulfilled threw a TypeError (README, old bug 6)
  it('createNote.fulfilled with a null list does not throw and starts a new list', () => {
    let next: NoteState | undefined
    expect(() => {
      next = reducer({ notes: null }, createFulfilled)
    }).not.toThrow()
    expect(next?.notes).toEqual([note])
  })

  it('createNote.fulfilled appends to an existing list', () => {
    const existing = makeNote('n0', 'First')
    const next = reducer({ notes: [existing] }, createFulfilled)
    expect(next.notes).toEqual([existing, note])
  })

  it('getNotes.pending sets null, getNotes.fulfilled sets the list', () => {
    let next = reducer({ notes: [note] }, getNotes.pending('req-2', '1'))
    expect(next.notes).toBeNull()
    next = reducer(next, getNotes.fulfilled([], 'req-3', '1'))
    expect(next.notes).toEqual([])
  })
})
