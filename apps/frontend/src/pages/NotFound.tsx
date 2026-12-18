import { Link } from 'react-router'
import { FaExclamationTriangle, FaHome } from 'react-icons/fa'

// The 404 page for unknown paths. CloudFront (locally: the gateway) answers
// every unknown path with index.html (SPA fallback), so React Router shows this page.
const NotFound = () => {
  return (
    <>
      <section className='heading'>
        <h1>
          <FaExclamationTriangle /> 404
        </h1>
        <p>Sorry, the page you are looking for does not exist</p>
      </section>

      <Link to='/' className='btn btn-reverse btn-block'>
        <FaHome /> Back to Home
      </Link>
    </>
  )
}

export default NotFound
