import axios from 'axios'
import type { NewTicketData, Ticket } from '../../types/api'
import { authConfig } from '../authHeader'

const API_URL = '/api/tickets'

const createTicket = async (ticketData: NewTicketData, token: string): Promise<Ticket> => {
  const response = await axios.post<Ticket>(API_URL, ticketData, authConfig(token))
  return response.data
}

const getTickets = async (token: string): Promise<Ticket[]> => {
  const response = await axios.get<Ticket[]>(API_URL, authConfig(token))
  return response.data
}

const getTicket = async (ticketId: string, token: string): Promise<Ticket> => {
  const response = await axios.get<Ticket>(`${API_URL}/${ticketId}`, authConfig(token))
  return response.data
}

const closeTicket = async (ticketId: string, token: string): Promise<Ticket> => {
  const response = await axios.put<Ticket>(
    `${API_URL}/${ticketId}`,
    { status: 'closed' },
    authConfig(token),
  )
  return response.data
}

const ticketService = { createTicket, getTickets, getTicket, closeTicket }

export default ticketService
