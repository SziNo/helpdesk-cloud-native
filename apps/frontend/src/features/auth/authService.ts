import axios from 'axios'
import type { LoginData, RegisterData, User } from '../../types/api'

const API_URL = '/api/users'

// The token is kept in localStorage like before (an httpOnly cookie is an open point)
const STORAGE_KEY = 'user'

const register = async (userData: RegisterData): Promise<User> => {
  const response = await axios.post<User>(API_URL, userData)
  localStorage.setItem(STORAGE_KEY, JSON.stringify(response.data))
  return response.data
}

const login = async (userData: LoginData): Promise<User> => {
  const response = await axios.post<User>(`${API_URL}/login`, userData)
  localStorage.setItem(STORAGE_KEY, JSON.stringify(response.data))
  return response.data
}

const logout = (): void => localStorage.removeItem(STORAGE_KEY)

function isUser(value: unknown): value is User {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Record<string, unknown>
  return ['id', 'name', 'email', 'token'].every((key) => typeof v[key] === 'string')
}

// The saved user, or null. A broken value, or one saved by the old MERN app
// (with _id instead of id), counts as logged out.
const loadUser = (): User | null => {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null')
    return isUser(value) ? value : null
  } catch {
    return null
  }
}

const authService = { register, login, logout, loadUser }

export default authService
