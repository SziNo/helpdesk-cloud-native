import { FaArrowCircleLeft } from 'react-icons/fa'
import { useNavigate } from 'react-router'

// Goes back in the browser history: a real "back" button
const BackButton = () => {
  const navigate = useNavigate()
  return (
    <button className='btn btn-reverse btn-back' onClick={() => void navigate(-1)}>
      <FaArrowCircleLeft /> Back
    </button>
  )
}

export default BackButton
