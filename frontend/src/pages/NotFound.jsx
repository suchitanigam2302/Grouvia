import { Link } from 'react-router-dom'

import { Empty } from '../components/Feedback'

export function NotFound() {
  return (
    <Empty title="This page does not exist">
      <Link to="/">Go to your trips</Link>
    </Empty>
  )
}
