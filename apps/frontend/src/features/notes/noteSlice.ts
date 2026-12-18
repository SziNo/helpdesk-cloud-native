import { createSlice } from '@reduxjs/toolkit'
import { createAppAsyncThunk } from '../../app/hooks'
import type { Note } from '../../types/api'
import { extractErrorMessage } from '../../utils'
import { getToken } from '../authHeader'
import noteService from './noteService'

// NOTE: null means "loading"; the component handles errors from the thunk itself
export interface NoteState {
  notes: Note[] | null
}

const initialState: NoteState = {
  notes: null,
}

export const getNotes = createAppAsyncThunk(
  'notes/getAll',
  async (ticketId: string, thunkAPI) => {
    try {
      return await noteService.getNotes(ticketId, getToken(thunkAPI.getState()))
    } catch (error) {
      return thunkAPI.rejectWithValue(extractErrorMessage(error))
    }
  },
)

export const createNote = createAppAsyncThunk(
  'notes/create',
  async ({ noteText, ticketId }: { noteText: string; ticketId: string }, thunkAPI) => {
    try {
      return await noteService.createNote(noteText, ticketId, getToken(thunkAPI.getState()))
    } catch (error) {
      return thunkAPI.rejectWithValue(extractErrorMessage(error))
    }
  },
)

export const noteSlice = createSlice({
  name: 'note',
  initialState,
  reducers: {},
  extraReducers: (builder) => {
    builder
      .addCase(getNotes.pending, (state) => {
        // null while loading: the page shows a spinner
        state.notes = null
      })
      .addCase(getNotes.fulfilled, (state, action) => {
        state.notes = action.payload
      })
      .addCase(createNote.fulfilled, (state, action) => {
        // FIX (old bug 6): if loading the notes failed, notes is null and push crashed
        if (state.notes) {
          state.notes.push(action.payload)
        } else {
          state.notes = [action.payload]
        }
      })
  },
})

export default noteSlice.reducer
