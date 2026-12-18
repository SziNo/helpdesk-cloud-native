// Login form: rejected and successful login (mocked API, no network)
import { describe, it, expect, vi } from 'vitest'
import { screen } from '@testing-library/react'
import userEvent, { type UserEvent } from '@testing-library/user-event'
import { AxiosError, AxiosHeaders } from 'axios'
import Login from './Login'
import authService from '../features/auth/authService'
import { renderWithProviders, testUser } from '../test/renderWithProviders'

// authService is mocked: no real HTTP request is sent
vi.mock('../features/auth/authService', () => ({
  default: { login: vi.fn(), register: vi.fn(), logout: vi.fn(), loadUser: () => null },
}))

const fillAndSubmit = async (user: UserEvent) => {
  await user.type(screen.getByPlaceholderText('Enter your email'), 'elek@example.com')
  await user.type(screen.getByPlaceholderText('Enter password'), 'wrong-password')
  await user.click(screen.getByRole('button', { name: 'Submit' }))
}

describe('Login page', () => {
  it("shows the server's error message on a rejected login", async () => {
    // The shape of axios' 401 error
    const error = new AxiosError('Request failed with status code 401', 'ERR_BAD_REQUEST')
    error.response = {
      status: 401,
      statusText: 'Unauthorized',
      headers: {},
      config: { headers: new AxiosHeaders() },
      data: { message: 'Invalid credentials' },
    }
    vi.mocked(authService.login).mockRejectedValue(error)

    const user = userEvent.setup()
    const { store } = renderWithProviders(<Login />, { route: '/login' })
    await fillAndSubmit(user)

    expect(await screen.findByText('Invalid credentials')).toBeInTheDocument()
    expect(authService.login).toHaveBeenCalledWith({
      email: 'elek@example.com',
      password: 'wrong-password',
    })
    expect(store.getState().auth.user).toBeNull()
    // The form is still there
    expect(screen.getByRole('button', { name: 'Submit' })).toBeInTheDocument()
  })

  it('shows a welcome message and logs in on success', async () => {
    vi.mocked(authService.login).mockResolvedValue(testUser)

    const user = userEvent.setup()
    const { store } = renderWithProviders(<Login />, { route: '/login' })
    await fillAndSubmit(user)

    expect(await screen.findByText('Logged in as Teszt Elek')).toBeInTheDocument()
    expect(store.getState().auth.user).toEqual(testUser)
  })
})
