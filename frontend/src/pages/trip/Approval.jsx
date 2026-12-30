import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { api } from '../../api/client'
import { Avatar } from '../../components/Avatar'
import { Problem } from '../../components/Feedback'
import { ScoreBars } from '../../components/ScoreBars'
import { useAuth } from '../../context/AuthContext'
import { useCatalogue } from '../../context/CatalogueContext'
import { useAction } from '../../hooks/useAction'
import { listNames } from '../../lib/format'
import { NoItinerary } from './Itinerary'
import { Reflection } from './Reflection'
import { useTrip } from './TripLayout'

const DECISION = {
  pending: 'Has not answered',
  approved: 'Approved',
  changes_requested: 'Wants changes',
}

export function Approval() {
  const { trip, status, itinerary, nameOf } = useTrip()
  const { activityName } = useCatalogue()
  const { user } = useAuth()
  if (!itinerary) return <NoItinerary />

  const { approvals } = itinerary
  const own = approvals.find((a) => a.user_id === user.id)
  const pending = approvals.filter((a) => a.status === 'pending')
  const finalized = status === 'finalized'

  return (
    <>
      {finalized && <p className="success">Everyone approved. The trip is final.</p>}
      <section>
        <h2>Who has approved version {itinerary.version_number}</h2>
        <ul className="rows">
          {approvals.map((a) => (
            <li key={a.user_id} className="approval">
              <Avatar id={a.user_id} name={nameOf(a.user_id)} />
              <span className="row-title">{nameOf(a.user_id)}</span>
              <span className={`badge ${a.status}`}>{DECISION[a.status]}</span>
              {(a.feedback || a.rejected_activities.length > 0) && (
                <span className="muted">
                  {a.feedback}
                  {a.rejected_activities.length > 0 &&
                    ` Remove: ${listNames(a.rejected_activities.map(activityName))}.`}
                </span>
              )}
            </li>
          ))}
        </ul>
        <h3>Expected satisfaction</h3>
        <ScoreBars
          scores={approvals.map((a) => ({
            id: a.user_id,
            name: nameOf(a.user_id),
            score: a.satisfaction_score,
          }))}
        />
      </section>
      {!finalized && own && (
        <section>
          <h2>Your decision</h2>
          {own.status !== 'pending' && pending.length > 0 && (
            <p>
              Saved. Waiting for {listNames(pending.map((a) => nameOf(a.user_id)))}. You can still
              change your answer.
            </p>
          )}
          {pending.length === 0 && <Renegotiate />}
          {/* A new version needs a new decision, so the form starts again. */}
          <Decide key={itinerary.version_id} />
        </section>
      )}
      {!finalized && !own && (
        <p className="notice">
          You joined after this itinerary was created. Negotiate again on the Members tab to include
          your wishes.
        </p>
      )}
      {finalized && <Reflection tripId={trip.id} />}
    </>
  )
}

function Decide() {
  const { trip, itinerary, refresh } = useTrip()
  const { activityName } = useCatalogue()
  const navigate = useNavigate()
  const [asking, setAsking] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [rejected, setRejected] = useState([])

  const decide = useAction(async (approved) => {
    let result
    try {
      result = await api.post(`/trips/${trip.id}/itinerary/decision`, {
        version_id: itinerary.version_id,
        approved,
        feedback: approved ? null : feedback.trim() || null,
        rejected_activities: approved ? [] : rejected,
      })
    } finally {
      await refresh() // also after an error: the itinerary may have changed
    }
    setAsking(false)
    if (result.negotiation_started) navigate(`/trips/${trip.id}/negotiation`)
  })
  const toggle = (id) =>
    setRejected(rejected.includes(id) ? rejected.filter((r) => r !== id) : [...rejected, id])

  return (
    <>
      <Problem error={decide.error} />
      {!asking && (
        <div className="actions">
          <button type="button" disabled={decide.busy} onClick={() => decide.run(true)}>
            Approve
          </button>
          <button type="button" className="secondary" onClick={() => setAsking(true)}>
            Ask for changes
          </button>
        </div>
      )}
      {asking && (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            decide.run(false)
          }}
        >
          <label>
            What should change? The whole group can read this.
            <textarea
              value={feedback}
              onChange={(event) => setFeedback(event.target.value)}
              placeholder="More nature, and a slower pace please."
              maxLength={1000}
            />
          </label>
          <fieldset>
            <legend>Remove these activities</legend>
            {itinerary.items.map(({ activity_id: id }) => (
              <label key={id} className="check">
                <input
                  type="checkbox"
                  checked={rejected.includes(id)}
                  onChange={() => toggle(id)}
                />
                {activityName(id)}
              </label>
            ))}
          </fieldset>
          <p className="muted">
            When everyone has answered, the agents negotiate again with your changes.
          </p>
          <div className="actions">
            <button
              type="submit"
              disabled={decide.busy || (!feedback.trim() && rejected.length === 0)}
            >
              Send changes
            </button>
            <button type="button" className="secondary" onClick={() => setAsking(false)}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </>
  )
}

/** Normally this starts by itself. It cannot when, for example, a new member has no budget. */
function Renegotiate() {
  const { trip, refresh } = useTrip()
  const navigate = useNavigate()
  const start = useAction(async () => {
    await api.post(`/trips/${trip.id}/negotiation`)
    await refresh()
    navigate(`/trips/${trip.id}/negotiation`)
  })
  return (
    <div className="next-step">
      <p>Everyone has answered, and some want changes.</p>
      <Problem error={start.error} />
      <button type="button" onClick={start.run} disabled={start.busy}>
        Negotiate again
      </button>
    </div>
  )
}
