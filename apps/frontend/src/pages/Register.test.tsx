// Register form: the passwords must match before anything is sent
import { describe, it, expect, vi } from 'vitest'
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import Register from './Register'
import authService from '../features/auth/authService'
import { renderWithProviders } from '../test/renderWithProviders'

vi.mock('../features/auth/authService', () => ({
  default: { login: vi.fn(), register: vi.fn(), logout: vi.fn(), loadUser: () => null },
}))

describe('Register page', () => {
  it('shows "Passwords do not match" and calls no API', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Register />, { route: '/register' })

    await user.type(screen.getByPlaceholderText('Enter your name'), 'Teszt Elek')
    await user.type(screen.getByPlaceholderText('Enter your email'), 'elek@example.com')
    await user.type(screen.getByPlaceholderText('Enter password'), 'Correct-Horse-42')
    await user.type(screen.getByPlaceholderText('Confirm password'), 'Correct-Horse-43')
    await user.click(screen.getByRole('button', { name: 'Submit' }))

    expect(await screen.findByText('Passwords do not match')).toBeInTheDocument()
    expect(authService.register).not.toHaveBeenCalled()
  })

  it("shows the backend's password rule message", async () => {
    vi.mocked(authService.register).mockRejectedValue({
      response: { data: { message: 'This password is too common.' } },
    })
    const user = userEvent.setup()
    renderWithProviders(<Register />, { route: '/register' })

    await user.type(screen.getByPlaceholderText('Enter your name'), 'Teszt Elek')
    await user.type(screen.getByPlaceholderText('Enter your email'), 'elek@example.com')
    await user.type(screen.getByPlaceholderText('Enter password'), 'password')
    await user.type(screen.getByPlaceholderText('Confirm password'), 'password')
    await user.click(screen.getByRole('button', { name: 'Submit' }))

    expect(await screen.findByText('This password is too common.')).toBeInTheDocument()
  })
})
