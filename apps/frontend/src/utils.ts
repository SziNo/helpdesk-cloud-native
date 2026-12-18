import { toast } from 'react-toastify'

const FALLBACK_MESSAGE = 'Something went wrong'

// The backend's {"message": "..."} from an axios error, if there is one.
// Checked by shape (not with axios.isAxiosError), so any error-like object works.
function responseMessage(error: object): string | undefined {
  if (!('response' in error)) return undefined
  const response = error.response
  if (typeof response !== 'object' || response === null || !('data' in response)) return undefined
  const data = response.data
  if (typeof data !== 'object' || data === null || !('message' in data)) return undefined
  return typeof data.message === 'string' && data.message ? data.message : undefined
}

export function extractErrorMessage(error: unknown): string {
  if (typeof error === 'object' && error !== null) {
    const fromServer = responseMessage(error)
    if (fromServer) return fromServer
    if ('message' in error && typeof error.message === 'string') return error.message
  }
  return String(error)
}

// Shows the error of a rejected thunk (after unwrap()) as a toast.
// unwrap() rejects with our string (rejectWithValue) or, for an unexpected
// error, with an Error / SerializedError object: toast.error gets text in both cases.
export function toastError(error: unknown): void {
  const message = typeof error === 'string' ? error : error ? extractErrorMessage(error) : ''
  toast.error(message || FALLBACK_MESSAGE)
}
