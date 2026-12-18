import { combineReducers, configureStore } from '@reduxjs/toolkit'
import authReducer from '../features/auth/authSlice'
import ticketReducer from '../features/tickets/ticketSlice'
import notesReducer from '../features/notes/noteSlice'

export const rootReducer = combineReducers({
  auth: authReducer,
  tickets: ticketReducer,
  notes: notesReducer,
})

export type RootState = ReturnType<typeof rootReducer>

// A function, so every test can get its own fresh store
export const setupStore = (preloadedState?: Partial<RootState>) =>
  configureStore({ reducer: rootReducer, preloadedState })

export type AppStore = ReturnType<typeof setupStore>
export type AppDispatch = AppStore['dispatch']

export const store = setupStore()
