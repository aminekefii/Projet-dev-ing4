import { Link } from 'react-router-dom'
import { usePageTitle } from '../hooks/usePageTitle'

/** Root error boundary: shown when a page crashes while rendering. */
export default function RouteError() {
  usePageTitle('Something went wrong — TEK-UP Certified Students')
  return (
    <div className="container not-found">
      <h2>Something went <em>wrong</em></h2>
      <p>This page could not be displayed. Please go back to the home page.</p>
      <div className="main-blue-button"><Link to="/">Back to home</Link></div>
    </div>
  )
}
