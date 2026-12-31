import { Link, useNavigate } from 'react-router-dom'

import { api } from '../../api/client'
import { Empty, Problem } from '../../components/Feedback'
import { PlanCard } from '../../components/PlanCard'
import { useAction } from '../../hooks/useAction'
import { words } from '../../lib/format'
import { useTrip } from './TripLayout'

export function Results() {
  const { trip, status, negotiation, nameOf, refresh } = useTrip()
  const navigate = useNavigate()
  const choose = useAction(async (index) => {
    try {
      await api.post(`/trips/${trip.id}/alternatives/${index}`)
    } finally {
      await refresh()
    }
    navigate(`/trips/${trip.id}/itinerary`)
  })
  const last = negotiation.rounds.at(-1)

  // While a chosen plan becomes an itinerary the status is also "negotiating".
  if (!last || (status === 'negotiating' && !choose.busy)) {
    return (
      <Empty title="No results yet">
        <p>
          Follow the agents on the <Link to="../negotiation">Negotiation</Link> tab.
        </p>
      </Empty>
    )
  }
  if (status === 'failed') return <NoPlan round={last} />

  const agreed = last.status === 'consensus'
  if (agreed && status === 'planning') {
    return (
      <Empty title="The trip has changed">
        <p>
          The last plan no longer fits. <Link to="../members">Negotiate again</Link> to get a new
          one.
        </p>
      </Empty>
    )
  }
  const canChoose = !agreed && (status === 'planning' || choose.busy)
  const plans = agreed ? last.plans.slice(0, 1) : last.plans
  return (
    <>
      <section>
        <h2>{agreed ? 'The agents agreed on a plan' : 'The agents could not fully agree'}</h2>
        <p>
          {agreed
            ? 'Every member scores at least 50, and the group score is 65 or more.'
            : 'These are the best plans they found. Talk about them, then choose one for the group.'}
        </p>
        <Problem error={choose.error} />
        {choose.busy && <p role="status">Writing the itinerary. This can take 20 seconds.</p>}
      </section>
      <div className="plans">
        {plans.map((plan, index) => (
          <PlanCard key={index} plan={plan} nameOf={nameOf}>
            {canChoose && (
              <button type="button" disabled={choose.busy} onClick={() => choose.run(index)}>
                Choose this plan
              </button>
            )}
          </PlanCard>
        ))}
      </div>
      {!canChoose && (
        <p>
          <Link to="../itinerary" className="button">
            Open the itinerary
          </Link>
        </p>
      )}
    </>
  )
}

function NoPlan({ round }) {
  const { nameOf } = useTrip()
  return (
    <Empty title="The agents found no plan">
      {round.problem && <p>{round.problem}</p>}
      {round.blockers.length > 0 && (
        <>
          <p>Changing any one of these would open up options:</p>
          <ul>
            {round.blockers.map((b) => (
              <li key={`${b.user_id}-${b.limit}`}>
                {b.user_id === null ? 'The group' : nameOf(b.user_id)}: {words(b.limit)}
              </li>
            ))}
          </ul>
        </>
      )}
      <p>
        <Link to="../members">Change something and negotiate again</Link>
      </p>
    </Empty>
  )
}
