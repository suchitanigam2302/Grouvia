import { Link } from 'react-router-dom'

import { TRIP_STATUS, formatDate } from '../lib/format'

export function StatusBadge({ status }) {
  return <span className={`badge ${status}`}>{TRIP_STATUS[status]}</span>
}

export function TripList({ trips }) {
  if (trips.length === 0) return <p className="muted">No trips yet.</p>
  return (
    <ul className="rows">
      {trips.map((trip) => (
        <li key={trip.id}>
          <Link to={`/trips/${trip.id}`} className="row-title">
            {trip.title}
          </Link>
          <span className="muted">
            {formatDate(trip.start_date)} to {formatDate(trip.end_date)}
          </span>
          <StatusBadge status={trip.status} />
        </li>
      ))}
    </ul>
  )
}
