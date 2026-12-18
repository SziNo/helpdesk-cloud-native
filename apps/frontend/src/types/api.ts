// Types of the backend API (see apps/backend/README.md, "Endpoints").
// Every id is a UUID string; dates are ISO 8601 strings.

export const PRODUCTS = ['iPhone', 'Macbook Pro', 'Macbook Air', 'iMac', 'iPad'] as const
export type Product = (typeof PRODUCTS)[number]

export type TicketStatus = 'new' | 'open' | 'closed'

// The logged-in user, as register and login return it (stored in localStorage)
export interface User {
  id: string
  name: string
  email: string
  token: string
}

export interface RegisterData {
  name: string
  email: string
  password: string
}

export interface LoginData {
  email: string
  password: string
}

export interface Ticket {
  id: string
  user: string
  product: Product
  description: string
  status: TicketStatus
  createdAt: string
  updatedAt: string
}

export interface NewTicketData {
  product: Product
  description: string
}

export interface Note {
  id: string
  user: string
  ticket: string
  text: string
  isStaff: boolean
  createdAt: string
  updatedAt: string
}

// Every error response of the backend
export interface ApiError {
  message: string
}
