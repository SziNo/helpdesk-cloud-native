// Routing: unknown paths show the 404 page
import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { Provider } from 'react-redux'
import App from './App'
import { createTestStore } from './test/renderWithProviders'

// App has its own BrowserRouter, so we set the browser URL
const renderAt = (path: string) => {
  window.history.pushState({}, '', path)
  return render(
    <Provider store={createTestStore()}>
      <App />
    </Provider>,
  )
}

describe('App routing', () => {
  it('shows the NotFound page on an unknown path (/something)', () => {
    renderAt('/something')
    expect(screen.getByRole('heading', { name: /404/ })).toBeInTheDocument()
    const link = screen.getByRole('link', { name: /back to home/i })
    expect(link).toHaveAttribute('href', '/')
    // The header is still there
    expect(screen.getByRole('link', { name: 'Support Desk' })).toBeInTheDocument()
  })

  it('shows the NotFound page on a nested unknown path too', () => {
    renderAt('/something/deep/path')
    expect(screen.getByRole('heading', { name: /404/ })).toBeInTheDocument()
  })

  it('does not show the NotFound page on a known path (/)', () => {
    renderAt('/')
    expect(screen.getByRole('heading', { name: /what do you need help with/i })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /404/ })).not.toBeInTheDocument()
  })

  it('sends a logged-out user from a private page (/tickets) to the login page', () => {
    renderAt('/tickets')
    expect(screen.getByRole('heading', { name: /login/i })).toBeInTheDocument()
    expect(window.location.pathname).toBe('/login')
  })
})
