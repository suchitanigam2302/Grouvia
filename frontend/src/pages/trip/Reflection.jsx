import { useState } from 'react'
import { Link } from 'react-router-dom'

import { api } from '../../api/client'
import { Problem } from '../../components/Feedback'
import { useAction } from '../../hooks/useAction'

/** After the trip: feedback becomes private memories, once the member confirms them. */
export function Reflection({ tripId }) {
  const [text, setText] = useState('')
  const [drafts, setDrafts] = useState(null)
  const [saved, setSaved] = useState(false)
  const reflect = useAction(async () => {
    setDrafts(await api.post(`/trips/${tripId}/reflection`, { text }))
  })
  const save = useAction(async () => {
    await api.post('/me/memories', { contents: drafts, trip_id: tripId })
    setSaved(true)
  })

  if (saved) {
    return (
      <p className="success">
        Your agent will remember this. <Link to="/profile">See all memories</Link>
      </p>
    )
  }
  return (
    <section>
      <h2>How was the trip?</h2>
      <p className="muted">Only your agent learns from this. The group does not see it.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          reflect.run()
        }}
      >
        <label>
          Your feedback
          <textarea
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="I loved the quiet mornings, but the last day was too rushed."
            maxLength={2000}
            required
          />
        </label>
        <Problem error={reflect.error} />
        <button type="submit" disabled={reflect.busy || !text.trim()}>
          {reflect.busy ? 'Reading…' : 'Continue'}
        </button>
      </form>
      {drafts?.length === 0 && <p className="muted">Nothing to remember. Try adding detail.</p>}
      {drafts?.length > 0 && (
        <div className="drafts">
          <h3>Should your agent remember this?</h3>
          <ul className="rows">
            {drafts.map((draft) => (
              <li key={draft}>
                <span className="grow">{draft}</span>
                <button
                  type="button"
                  className="link"
                  aria-label={`Remove: ${draft}`}
                  onClick={() => setDrafts(drafts.filter((d) => d !== draft))}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
          <Problem error={save.error} />
          <button type="button" onClick={save.run} disabled={save.busy}>
            Save memories
          </button>
        </div>
      )}
    </section>
  )
}
