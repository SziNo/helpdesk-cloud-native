// For component tests: a fresh Redux store + a memory router + the toast container
import type { ReactElement } from 'react'
import { render } from '@testing-library/react'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router'
import { ToastContainer } from 'react-toastify'
import { setupStore, type AppStore, type RootState } from '../app/store'
import type { User } from '../types/api'

// Every test gets its own store (not the app's singleton)
export const createTestStore = (preloadedState?: Partial<RootState>) => setupStore(preloadedState)

export const testUser: User = {
  id: '0193b6a1-0000-7000-8000-000000000001',
  name: 'Teszt Elek',
  email: 'elek@example.com',
  token: 'test-token',
}

interface Options {
  route?: string
  // Render the UI on this route pattern, so useParams works (e.g. '/ticket/:ticketId')
  path?: string
  preloadedState?: Partial<RootState>
  store?: AppStore
}

export const renderWithProviders = (
  ui: ReactElement,
  { route = '/', path, preloadedState, store = createTestStore(preloadedState) }: Options = {},
) => {
  const result = render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[route]}>
        {path ? (
          <Routes>
            <Route path={path} element={ui} />
            <Route path='*' element={<div>other page</div>} />
          </Routes>
        ) : (
          ui
        )}
      </MemoryRouter>
      <ToastContainer />
    </Provider>,
  )
  return { store, ...result }
}
