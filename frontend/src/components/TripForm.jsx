import { useState } from 'react'

import { useAction } from '../hooks/useAction'
import { Problem } from './Feedback'

/** Name, dates and group budget, for a new trip or for changing an existing one. */
export function TripForm({ trip, label, onSave }) {
  const [start, setStart] = useState(trip?.start_date ?? '')
  const save = useAction((form) =>
    onSave({
      title: form.get('title'),
      start_date: form.get('start_date'),
      end_date: form.get('end_date'),
      group_budget: form.get('group_budget') || null,
    }),
  )

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        save.run(new FormData(event.currentTarget))
      }}
    >
      <label>
        Trip name
        <input name="title" maxLength={150} defaultValue={trip?.title} required />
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
          <input name="end_date" type="date" min={start} defaultValue={trip?.end_date} required />
        </label>
      </div>
      <label>
        Budget for the whole group in ₹ (optional)
        <input
          name="group_budget"
          type="number"
          min="1"
          step="any"
          inputMode="decimal"
          defaultValue={trip?.group_budget ? Number(trip.group_budget) : ''}
        />
      </label>
      <Problem error={save.error} />
      <button type="submit" disabled={save.busy}>
        {label}
      </button>
    </form>
  )
}
