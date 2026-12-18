import type { AxiosRequestConfig } from 'axios'
import type { RootState } from '../app/store'

// The token of the logged-in user. PrivateRoute only renders the protected
// pages when there is one, so a missing token is an unexpected state.
export const getToken = (state: RootState): string => {
  const token = state.auth.user?.token
  if (!token) throw new Error('Not authorized')
  return token
}

// The Bearer token header for the protected API calls
export const authConfig = (token: string): AxiosRequestConfig => ({
  headers: { Authorization: `Bearer ${token}` },
})
