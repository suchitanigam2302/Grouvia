import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { api } from '../../api/client'
import { Avatar } from '../../components/Avatar'
import { Loading, Problem } from '../../components/Feedback'
import { PreferenceChips } from '../../components/PreferenceChips'
import { PreferenceEditor } from '../../components/PreferenceEditor'
import { TripForm } from '../../components/TripForm'
import { useAuth } from '../../context/AuthContext'
import { useAction } from '../../hooks/useAction'
import { useApi } from '../../hooks/useApi'
import { listNames, money, words } from '../../lib/format'
import { useTrip } from './TripLayout'

export function TripMembers() {
  const { trip, status, members, refresh } = useTrip()
  const locked = status === 'negotiating' || status === 'finalized'

  return (
    <>
      <section>
        <h2>The group</h2>
        <ul className="member-grid">
          {members.map((m) => (
            <li key={m.user_id}>
              <h3 className="with-avatar">
                <Avatar id={m.user_id} name={m.name} />
                {m.name}
              </h3>
              <p className={m.has_budget ? 'muted' : 'waiting'}>
                {m.has_budget ? 'Budget set' : 'No budget yet'}
              </p>
              {m.preferences.length > 0 ? (
                <PreferenceChips preferences={m.preferences} />
              ) : (
                <p className="waiting">No preferences yet</p>
              )}
              {m.check_yourself.length > 0 && (
                <p className="notice">
                  Please check this yourselves, the app has no data for it:{' '}
                  {m.check_yourself.map(words).join(', ')}
                </p>
              )}
            </li>
          ))}
        </ul>
        {!locked && <StartNegotiation />}
      </section>
      {!locked && (
        <section>
          <h2>Your budget</h2>
          <p className="muted">
            For the whole trip. The group sees that you set one, but not the amount. The lowest
            budget limits the plan, so others may guess it.
          </p>
          <Budget tripId={trip.id} onSaved={refresh} />
        </section>
      )}
      {!locked && (
        <section>
          <h2>Your wishes for this trip only</h2>
          <p className="muted">These add to your profile and replace it where they differ.</p>
          <PreferenceEditor tripId={trip.id} onChange={refresh} />
        </section>
      )}
      {status !== 'negotiating' && <TripDetails />}
    </>
  )
}

function TripDetails() {
  const { trip, status, members, refresh } = useTrip()
  const { user } = useAuth()
  const navigate = useNavigate()
  const [editing, setEditing] = useState(false)
  const canEdit = status !== 'finalized'
  const canDelete = members.some((m) => m.user_id === user.id && m.role === 'owner')
  const remove = useAction(async () => {
    if (!window.confirm(`Delete "${trip.title}" for the whole group? This cannot be undone.`))
      return
    await api.delete(`/trips/${trip.id}`)
    navigate(`/groups/${trip.group_id}`)
  })
  if (!canEdit && !canDelete) return null

  return (
    <section>
      <h2>Trip details</h2>
      {trip.group_budget && <p>Budget for the whole group: {money(trip.group_budget)}</p>}
      {editing && canEdit ? (
        <>
          {status === 'awaiting_approval' && (
            <p className="notice">
              New dates or a new budget make the current itinerary invalid. The agents then have to
              negotiate again.
            </p>
          )}
          <TripForm
            trip={trip}
            label="Save changes"
            onSave={async (data) => {
              await api.put(`/trips/${trip.id}`, data)
              await refresh()
              setEditing(false)
            }}
          />
          <button type="button" className="link" onClick={() => setEditing(false)}>
            Cancel
          </button>
        </>
      ) : (
        <div className="actions">
          {canEdit && (
            <button type="button" className="secondary" onClick={() => setEditing(true)}>
              Change name, dates or budget
            </button>
          )}
          {canDelete && (
            <button
              type="button"
              className="secondary danger"
              disabled={remove.busy}
              onClick={remove.run}
            >
              Delete trip
            </button>
          )}
        </div>
      )}
      <Problem error={remove.error} />
    </section>
  )
}

function StartNegotiation() {
  const { trip, status, members, negotiation, refresh } = useTrip()
  const navigate = useNavigate()
  const start = useAction(async () => {
    await api.post(`/trips/${trip.id}/negotiation`)
    await refresh()
    navigate(`/trips/${trip.id}/negotiation`)
  })
  const missing = members.filter((m) => !m.has_budget).map((m) => m.name)

  return (
    <div className="next-step">
      {missing.length > 0 && <p>Waiting for a budget from {listNames(missing)}.</p>}
      {status === 'awaiting_approval' && (
        <p>There is already an itinerary. A new negotiation replaces it.</p>
      )}
      <Problem error={start.error} />
      <button type="button" onClick={start.run} disabled={start.busy || missing.length > 0}>
        {negotiation.run_number ? 'Negotiate again' : 'Start negotiation'}
      </button>
    </div>
  )
}

function Budget({ tripId, onSaved }) {
  const { data, error, loading, reload } = useApi(`/trips/${tripId}/budget`)
  const save = useAction(async (form) => {
    await api.put(`/trips/${tripId}/budget`, { amount: form.get('amount') })
    await Promise.all([reload(), onSaved()])
  })
  if (loading) return <Loading />

  return (
    <>
      <Problem error={error ?? save.error} />
      <form
        className="inline-form"
        onSubmit={(event) => {
          event.preventDefault()
          save.run(new FormData(event.currentTarget))
        }}
      >
        <label>
          Amount in ₹
          <input
            name="amount"
            type="number"
            min="1"
            step="any"
            inputMode="decimal"
            defaultValue={data ? Number(data.amount) : ''}
            required
          />
        </label>
        <button type="submit" disabled={save.busy}>
          {data ? 'Update budget' : 'Save budget'}
        </button>
      </form>
    </>
  )
}
