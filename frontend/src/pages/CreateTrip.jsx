import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { api } from '../api/client'
import { Plane } from '../components/Art'
import { Problem } from '../components/Feedback'
import { PageHead } from '../components/PageHead'
import { useAction } from '../hooks/useAction'

export function CreateTrip() {
  const { groupId } = useParams()
  const navigate = useNavigate()
  const [start, setStart] = useState('')
  const submit = useAction(async (form) => {
    const trip = await api.post(`/groups/${groupId}/trips`, {
      title: form.get('title'),
      start_date: form.get('start_date'),
      end_date: form.get('end_date'),
      group_budget: form.get('group_budget') || null,
    })
    navigate(`/trips/${trip.id}`)
  })

  return (
    <div className="narrow">
      <PageHead
        title="Plan a trip"
        intro="The agents choose the destination, so you only need dates."
        art={<Plane />}
      />
      <section>
        <form
          onSubmit={(event) => {
            event.preventDefault()
            submit.run(new FormData(event.currentTarget))
          }}
        >
          <label>
            Trip name
            <input name="title" maxLength={150} required />
          </label>
          <div className="two">
            <label>
              First day
              <input
                name="start_date"
                type="date"
                value={start}
                onChange={(event) => setStart(event.target.value)}
                required
              />
            </label>
            <label>
              Last day
              <input name="end_date" type="date" min={start} required />
            </label>
          </div>
          <label>
            Budget for the whole group in ₹ (optional)
            <input name="group_budget" type="number" min="1" step="any" inputMode="decimal" />
          </label>
          <Problem error={submit.error} />
          <button type="submit" disabled={submit.busy}>
            Create trip
          </button>
        </form>
      </section>
    </div>
  )
}
