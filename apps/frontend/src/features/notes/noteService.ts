import axios from 'axios'
import type { Note } from '../../types/api'
import { authConfig } from '../authHeader'

const notesUrl = (ticketId: string) => `/api/tickets/${ticketId}/notes`

const getNotes = async (ticketId: string, token: string): Promise<Note[]> => {
  const response = await axios.get<Note[]>(notesUrl(ticketId), authConfig(token))
  return response.data
}

const createNote = async (noteText: string, ticketId: string, token: string): Promise<Note> => {
  const response = await axios.post<Note>(notesUrl(ticketId), { text: noteText }, authConfig(token))
  return response.data
}

const noteService = { getNotes, createNote }

export default noteService
