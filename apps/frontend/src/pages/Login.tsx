import { useState, type ChangeEvent, type FormEvent } from 'react'
import { toast } from 'react-toastify'
import { useNavigate } from 'react-router'
import { FaSignInAlt } from 'react-icons/fa'
import { useAppDispatch, useAppSelector } from '../app/hooks'
import { login } from '../features/auth/authSlice'
import Spinner from '../components/Spinner'
import { toastError } from '../utils'

const Login = () => {
  const [formData, setFormData] = useState({ email: '', password: '' })
  const { email, password } = formData

  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const { isLoading } = useAppSelector((state) => state.auth)

  const onChange = (e: ChangeEvent<HTMLInputElement>) => {
    setFormData((prevState) => ({ ...prevState, [e.target.name]: e.target.value }))
  }

  // NOTE: no useEffect: the result of the thunk is handled right here, in the
  // event handler (https://react.dev/learn/keeping-components-pure#where-you-can-cause-side-effects)
  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()

    dispatch(login({ email, password }))
      .unwrap()
      .then((user) => {
        toast.success(`Logged in as ${user.name}`)
        void navigate('/')
      })
      .catch(toastError)
  }

  if (isLoading) {
    return <Spinner />
  }

  return (
    <>
      <section className='heading'>
        <h1>
          <FaSignInAlt /> Login
        </h1>
        <p>Please log in to get support</p>
      </section>

      <section className='form'>
        <form onSubmit={onSubmit}>
          <div className='form-group'>
            <input
              type='email'
              className='form-control'
              id='email'
              name='email'
              value={email}
              onChange={onChange}
              placeholder='Enter your email'
              required
            />
          </div>
          <div className='form-group'>
            <input
              type='password'
              className='form-control'
              id='password'
              name='password'
              value={password}
              onChange={onChange}
              placeholder='Enter password'
              required
            />
          </div>
          <div className='form-group'>
            <button className='btn btn-block'>Submit</button>
          </div>
        </form>
      </section>
    </>
  )
}

export default Login
