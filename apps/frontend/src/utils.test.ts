// extractErrorMessage and toastError
import { describe, it, expect, vi } from 'vitest'
import { AxiosError, AxiosHeaders } from 'axios'
import { toast } from 'react-toastify'
import { extractErrorMessage, toastError } from './utils'

// We watch toast.error; no real toast is shown
vi.mock('react-toastify', () => ({ toast: { error: vi.fn() } }))

const axiosError = (status: number, message: string) =>
  new AxiosError(`Request failed with status code ${status}`, 'ERR_BAD_REQUEST', undefined, null, {
    status,
    statusText: '',
    headers: {},
    config: { headers: new AxiosHeaders() },
    data: { message },
  })

describe('extractErrorMessage', () => {
  it("prefers the server's message of an axios error", () => {
    expect(extractErrorMessage(axiosError(401, 'Invalid credentials'))).toBe('Invalid credentials')
  })

  it('otherwise gives the message of the Error', () => {
    expect(extractErrorMessage(new TypeError('Network problem'))).toBe('Network problem')
  })
})

describe('toastError', () => {
  it('shows a string (rejectWithValue) as it is', () => {
    toastError('Ticket not found')
    expect(toast.error).toHaveBeenCalledWith('Ticket not found')
  })

  it('shows the message of an Error object (not the object)', () => {
    toastError(new TypeError("Cannot read properties of null (reading 'map')"))
    expect(toast.error).toHaveBeenCalledWith("Cannot read properties of null (reading 'map')")
  })

  it('gives text for an RTK SerializedError (a plain object) too', () => {
    toastError({ name: 'TypeError', message: 'Serialized error' })
    expect(toast.error).toHaveBeenCalledWith('Serialized error')
  })

  it("gives the server's message for an axios-like error", () => {
    toastError({ message: 'Request failed', response: { data: { message: 'Not authorized' } } })
    expect(toast.error).toHaveBeenCalledWith('Not authorized')
  })

  it('gives a general text for a missing error or an empty message', () => {
    toastError(undefined)
    toastError('')
    toastError({ message: '' })
    expect(toast.error).toHaveBeenCalledTimes(3)
    for (const [message] of vi.mocked(toast.error).mock.calls) {
      expect(message).toBe('Something went wrong')
    }
  })
})
