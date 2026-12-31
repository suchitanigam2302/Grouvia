import { Link, NavLink, Outlet, useOutletContext, useParams } from 'react-router-dom'

import { Plane } from '../../components/Art'
import { Loading, Problem } from '../../components/Feedback'
import { PageHead } from '../../components/PageHead'
import { StatusBadge } from '../../components/TripList'
import { useApi } from '../../hooks/useApi'
import { usePolling } from '../../hooks/usePolling'
import { formatDate } from '../../lib/format'

const TABS = [
  ['members', 'Members'],
  ['negotiation', 'Negotiation'],
  ['results', 'Results'],
  ['itinerary', 'Itinerary'],
  ['approval', 'Approval'],
]

/** What every tab of a trip needs. Loaded once here and kept up to date. */
export const useTrip = () => useOutletContext()

export function TripLayout() {
  const { tripId } = useParams()
  // A new key resets everything when the user moves to another trip.
  return <TripData key={tripId} tripId={Number(tripId)} />
}

function TripData({ tripId }) {
  const path = `/trips/${tripId}`
  const trip = useApi(path)
  const members = useApi(`${path}/members`)
  const negotiation = useApi(`${path}/negotiation`)
  const status = negotiation.data?.trip_status
  const hasItinerary = status === 'awaiting_approval' || status === 'finalized'
  const itinerary = useApi(hasItinerary ? `${path}/itinerary` : null)

  const refresh = () =>
    Promise.all([trip, members, negotiation, itinerary].map((part) => part.reload()))
  // Fast while agents work. Slower otherwise, to notice what other members do.
  const negotiating = status === 'negotiating'
  usePolling(negotiating ? negotiation.reload : refresh, negotiating ? 1500 : 5000)

  const parts = [trip, members, negotiation]
  const missing = parts.find((part) => part.error && !part.data)
  if (missing) return <Problem error={missing.error} />
  if (parts.some((part) => !part.data)) return <Loading />

  const nameOf = (userId) => members.data.find((m) => m.user_id === userId)?.name ?? 'Former member'
  const context = {
    trip: trip.data,
    status,
    members: members.data,
    negotiation: negotiation.data,
    itinerary: itinerary.data,
    itineraryError: itinerary.error,
    nameOf,
    refresh,
  }

  return (
    <>
      <PageHead
        before={<Link to={`/groups/${trip.data.group_id}`}>Back to the group</Link>}
        title={trip.data.title}
        intro={`${formatDate(trip.data.start_date)} to ${formatDate(trip.data.end_date)}`}
        action={<StatusBadge status={status} />}
        art={<Plane />}
      />
      <nav className="tabs" aria-label="Trip">
        {TABS.map(([to, label]) => (
          <NavLink key={to} to={to}>
            {label}
          </NavLink>
        ))}
      </nav>
      {negotiation.error && <Problem error={negotiation.error} />}
      <Outlet context={context} />
    </>
  )
}
