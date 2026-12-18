import { createSlice } from '@reduxjs/toolkit'
import { createAppAsyncThunk } from '../../app/hooks'
import type { NewTicketData, Ticket } from '../../types/api'
import { extractErrorMessage } from '../../utils'
import { getToken } from '../authHeader'
import ticketService from './ticketService'

// NOTE: no isLoading / isSuccess / isError / message: "not loaded yet" is null,
// and the component handles the result of the thunk itself (unwrap()).
export interface TicketState {
  tickets: Ticket[] | null
  ticket: Ticket | null
}

const initialState: TicketState = {
  tickets: null,
  ticket: null,
}

export const createTicket = createAppAsyncThunk(
  'tickets/create',
  async (ticketData: NewTicketData, thunkAPI) => {
    try {
      return await ticketService.createTicket(ticketData, getToken(thunkAPI.getState()))
    } catch (error) {
      return thunkAPI.rejectWithValue(extractErrorMessage(error))
    }
  },
)

export const getTickets = createAppAsyncThunk('tickets/getAll', async (_: void, thunkAPI) => {
  try {
    return await ticketService.getTickets(getToken(thunkAPI.getState()))
  } catch (error) {
    return thunkAPI.rejectWithValue(extractErrorMessage(error))
  }
})

export const getTicket = createAppAsyncThunk(
  'tickets/get',
  async (ticketId: string, thunkAPI) => {
    try {
      return await ticketService.getTicket(ticketId, getToken(thunkAPI.getState()))
    } catch (error) {
      return thunkAPI.rejectWithValue(extractErrorMessage(error))
    }
  },
)

export const closeTicket = createAppAsyncThunk(
  'tickets/close',
  async (ticketId: string, thunkAPI) => {
    try {
      return await ticketService.closeTicket(ticketId, getToken(thunkAPI.getState()))
    } catch (error) {
      return thunkAPI.rejectWithValue(extractErrorMessage(error))
    }
  },
)

export const ticketSlice = createSlice({
  name: 'ticket',
  initialState,
  reducers: {},
  extraReducers: (builder) => {
    builder
      .addCase(getTickets.pending, (state) => {
        // The list page clears the single ticket: the ticket page then shows
        // its spinner until the next ticket is loaded
        state.ticket = null
      })
      .addCase(getTickets.fulfilled, (state, action) => {
        state.tickets = action.payload
      })
      .addCase(getTicket.fulfilled, (state, action) => {
        state.ticket = action.payload
      })
      .addCase(closeTicket.fulfilled, (state, action) => {
        state.ticket = action.payload
        // FIX (old bug 6): the list is only updated if it is loaded. After a
        // reload (F5) on /ticket/:id it is still null; the old code crashed
        // here, so no toast and no redirect came. /tickets reloads it anyway.
        if (state.tickets) {
          state.tickets = state.tickets.map((ticket) =>
            ticket.id === action.payload.id ? action.payload : ticket,
          )
        }
      })
  },
})

export default ticketSlice.reducer
