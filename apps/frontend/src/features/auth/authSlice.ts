import { createAction, createSlice } from '@reduxjs/toolkit'
import { createAppAsyncThunk } from '../../app/hooks'
import type { LoginData, RegisterData, User } from '../../types/api'
import { extractErrorMessage } from '../../utils'
import authService from './authService'

export interface AuthState {
  user: User | null
  isLoading: boolean
}

// NOTE: no isSuccess / isError / message: success is "user is set", and the
// component gets the error from the rejected thunk (unwrap()).
const initialState: AuthState = {
  user: authService.loadUser(),
  isLoading: false,
}

export const register = createAppAsyncThunk(
  'auth/register',
  async (user: RegisterData, thunkAPI) => {
    try {
      return await authService.register(user)
    } catch (error) {
      return thunkAPI.rejectWithValue(extractErrorMessage(error))
    }
  },
)

export const login = createAppAsyncThunk('auth/login', async (user: LoginData, thunkAPI) => {
  try {
    return await authService.login(user)
  } catch (error) {
    return thunkAPI.rejectWithValue(extractErrorMessage(error))
  }
})

// No thunk needed: logging out is not async. The prepare callback clears localStorage.
export const logout = createAction('auth/logout', () => {
  authService.logout()
  return { payload: undefined }
})

export const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {},
  extraReducers: (builder) => {
    builder
      .addCase(logout, (state) => {
        state.user = null
      })
      .addCase(register.pending, (state) => {
        state.isLoading = true
      })
      .addCase(register.fulfilled, (state, action) => {
        state.user = action.payload
        state.isLoading = false
      })
      .addCase(register.rejected, (state) => {
        state.isLoading = false
      })
      .addCase(login.pending, (state) => {
        state.isLoading = true
      })
      .addCase(login.fulfilled, (state, action) => {
        state.user = action.payload
        state.isLoading = false
      })
      .addCase(login.rejected, (state) => {
        state.isLoading = false
      })
  },
})

export default authSlice.reducer
