// Shared Vitest setup (runs before every test file)
import '@testing-library/jest-dom/vitest'
import { afterEach } from 'vitest'
import { cleanup } from '@testing-library/react'

// The Ticket page calls Modal.setAppElement('#root') when it is imported,
// so the #root element must exist (like in index.html)
if (!document.getElementById('root')) {
  const root = document.createElement('div')
  root.id = 'root'
  document.body.appendChild(root)
}

// After every test: unmount and clear localStorage, so the tests do not
// depend on each other or on their order
afterEach(() => {
  cleanup()
  localStorage.clear()
})
