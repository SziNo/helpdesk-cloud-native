// authSlice: register / login keep the user, logout clears it (also from localStorage)
import { describe, it, expect, vi } from 'vitest'
import axios from 'axios'
import { createTestStore, testUser } from '../../test/renderWithProviders'
import { login, logout, register } from './authSlice'
import authService from './authService'

vi.mock('axios')

describe('authSlice', () => {
  it('login stores the user in the state and in localStorage', async () => {
    vi.mocked(axios.post).mockResolvedValue({ data: testUser })
    const store = createTestStore()

    await store.dispatch(login({ email: testUser.email, password: 'pw' })).unwrap()

    expect(axios.post).toHaveBeenCalledWith('/api/users/login', {
      email: testUser.email,
      password: 'pw',
    })
    expect(store.getState().auth).toEqual({ user: testUser, isLoading: false })
    expect(authService.loadUser()).toEqual(testUser)
  })

  it('register stores the user; a rejection gives the server message', async () => {
    vi.mocked(axios.post).mockResolvedValueOnce({ data: testUser })
    const store = createTestStore()
    await store.dispatch(register({ name: 'Teszt Elek', email: testUser.email, password: 'pw' }))
    expect(axios.post).toHaveBeenCalledWith('/api/users', expect.any(Object))
    expect(store.getState().auth.user).toEqual(testUser)

    vi.mocked(axios.post).mockRejectedValueOnce({
      response: { data: { message: 'This password is too common.' } },
    })
    const fresh = createTestStore()
    await expect(
      fresh.dispatch(register({ name: 'A', email: 'a@example.com', password: 'password' })).unwrap(),
    ).rejects.toBe('This password is too common.')
    expect(fresh.getState().auth).toEqual({ user: null, isLoading: false })
  })

  it('logout clears the user and localStorage', () => {
    localStorage.setItem('user', JSON.stringify(testUser))
    const store = createTestStore({ auth: { user: testUser, isLoading: false } })

    store.dispatch(logout())

    expect(store.getState().auth.user).toBeNull()
    expect(localStorage.getItem('user')).toBeNull()
  })

  it('a user saved by the old MERN app (_id instead of id) counts as logged out', () => {
    localStorage.setItem('user', JSON.stringify({ _id: 'x', name: 'A', email: 'a@x.hu', token: 't' }))
    expect(authService.loadUser()).toBeNull()
    localStorage.setItem('user', 'not json')
    expect(authService.loadUser()).toBeNull()
  })
})
