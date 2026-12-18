import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { toast } from 'react-toastify'
import { useAppDispatch, useAppSelector } from '../app/hooks'
import { createTicket } from '../features/tickets/ticketSlice'
import BackButton from '../components/BackButton'
import { PRODUCTS, type Product } from '../types/api'
import { toastError } from '../utils'

const isProduct = (value: string): value is Product => (PRODUCTS as readonly string[]).includes(value)

const NewTicket = () => {
  const { user } = useAppSelector((state) => state.auth)

  const [product, setProduct] = useState<Product>('iPhone')
  const [description, setDescription] = useState('')

  const dispatch = useAppDispatch()
  const navigate = useNavigate()

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    dispatch(createTicket({ product, description }))
      .unwrap()
      .then(() => {
        void navigate('/tickets')
        toast.success('New ticket created!')
      })
      .catch(toastError)
  }

  return (
    <>
      <BackButton />
      <section className='heading'>
        <h1>Create New Ticket</h1>
        <p>Please fill out the form below</p>
      </section>

      <section className='form'>
        <div className='form-group'>
          <label htmlFor='name'>Customer Name</label>
          <input id='name' type='text' value={user?.name ?? ''} disabled className='form-control' />
        </div>
        <div className='form-group'>
          <label htmlFor='email'>Customer Email</label>
          <input
            id='email'
            type='email'
            value={user?.email ?? ''}
            disabled
            className='form-control'
          />
        </div>
        <form onSubmit={onSubmit}>
          <div className='form-group'>
            <label htmlFor='product'>Product</label>
            <select
              name='product'
              id='product'
              value={product}
              onChange={(e) => {
                if (isProduct(e.target.value)) setProduct(e.target.value)
              }}
            >
              {PRODUCTS.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </div>
          <div className='form-group'>
            <label htmlFor='description'>Description of the issue</label>
            <textarea
              name='description'
              id='description'
              className='form-control'
              placeholder='Description'
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            ></textarea>
          </div>
          <div className='form-group'>
            <button className='btn btn-block'>Submit</button>
          </div>
        </form>
      </section>
    </>
  )
}

export default NewTicket
