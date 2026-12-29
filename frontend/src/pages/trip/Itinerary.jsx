import { Link } from 'react-router-dom'

import { Empty, Loading, Problem } from '../../components/Feedback'
import { useCatalogue } from '../../context/CatalogueContext'
import { clock, dateOfDay, money, tripDays } from '../../lib/format'
import { useTrip } from './TripLayout'

/** Shown by the itinerary and approval tabs while there is nothing to show. */
export function NoItinerary() {
  const { status, itineraryError } = useTrip()
  if (itineraryError) return <Problem error={itineraryError} />
  if (status === 'awaiting_approval' || status === 'finalized') return <Loading />
  return (
    <Empty title="No itinerary yet">
      <p>
        {status === 'negotiating'
          ? 'The agents are working on it.'
          : 'It appears after the agents agree or the group chooses a plan.'}{' '}
        <Link to="../negotiation">Open the negotiation</Link>
      </p>
    </Empty>
  )
}

export function Itinerary() {
  const { trip, status, itinerary } = useTrip()
  const { activityName, destinationOfActivity } = useCatalogue()
  if (!itinerary) return <NoItinerary />

  const people = itinerary.approvals.length
  const activitiesCost = itinerary.items.reduce((sum, i) => sum + Number(i.estimated_cost), 0)
  const perPerson = Number(itinerary.total_cost) / people
  const days = Array.from({ length: tripDays(trip) }, (_, i) => i + 1)

  return (
    <>
      <section className="plain">
        <h2>
          {destinationOfActivity(itinerary.items[0]?.activity_id)}, version{' '}
          {itinerary.version_number}
        </h2>
        <dl className="facts">
          <div>
            <dt>Per person</dt>
            <dd>{money(perPerson)}</dd>
          </div>
          <div>
            <dt>Of that, activities</dt>
            <dd>{money(activitiesCost)}</dd>
          </div>
          <div>
            <dt>Of that, stay and food</dt>
            <dd>{money(perPerson - activitiesCost)}</dd>
          </div>
          <div>
            <dt>Group of {people}</dt>
            <dd>{money(itinerary.total_cost)}</dd>
          </div>
        </dl>
        <p className="muted">Estimates, not live prices. Travel from home is not included.</p>
        {status === 'awaiting_approval' && (
          <Link to="../approval" className="button">
            Approve or ask for changes
          </Link>
        )}
      </section>
      <ol className="days">
        {days.map((number) => {
          const items = itinerary.items.filter((i) => i.day_number === number)
          return (
            <li key={number}>
              <h3>
                Day {number} <span className="muted">{dateOfDay(trip.start_date, number)}</span>
              </h3>
              {items.length === 0 && <p className="muted">Free day</p>}
              <ul className="rows">
                {items.map((item) => (
                  <li key={item.activity_id}>
                    <span className="time">
                      {clock(item.start_time)} to {clock(item.end_time)}
                    </span>
                    <span className="grow">{activityName(item.activity_id)}</span>
                    <span className="muted">
                      {Number(item.estimated_cost) === 0 ? 'Free' : money(item.estimated_cost)}
                    </span>
                  </li>
                ))}
              </ul>
            </li>
          )
        })}
      </ol>
    </>
  )
}
