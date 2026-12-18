import { useEffect } from 'react'
import { useAppDispatch, useAppSelector } from '../app/hooks'
import { getTickets } from '../features/tickets/ticketSlice'
import Spinner from '../components/Spinner'
import BackButton from '../components/BackButton'
import TicketItem from '../components/TicketItem'
import { toastError } from '../utils'

const Tickets = () => {
  const { tickets } = useAppSelector((state) => state.tickets)
  const dispatch = useAppDispatch()

  useEffect(() => {
    dispatch(getTickets()).unwrap().catch(toastError)
  }, [dispatch])

  // NOTE: no separate loading state: no list yet means loading; an existing
  // list is refreshed in the background
  if (!tickets) {
    return <Spinner />
  }

  return (
    <>
      <BackButton />
      <div className='tickets'>
        <div className='ticket-headings'>
          <div>Date</div>
          <div>Product</div>
          <div>Status</div>
          <div></div>
        </div>
        {tickets.map((ticket) => (
          <TicketItem key={ticket.id} ticket={ticket} />
        ))}
      </div>
    </>
  )
}

export default Tickets
