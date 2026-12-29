import { useState } from 'react'

import { api } from '../api/client'
import { useCatalogue } from '../context/CatalogueContext'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { words } from '../lib/format'
import { Loading, Problem } from './Feedback'

const IMPORTANCE = ['Minor', 'Low', 'Medium', 'High', 'Very high']
const CATEGORIES = ['activity', 'destination', 'food', 'pace', 'other']

/** Edits permanent preferences, or those of one trip when tripId is given. */
export function PreferenceEditor({ tripId = null, onChange }) {
  const query = tripId === null ? '' : `?trip_id=${tripId}`
  const { data, error, loading, reload } = useApi(`/me/preferences${query}`)
  const [drafts, setDrafts] = useState([])

  async function refresh() {
    await reload()
    onChange?.()
  }

  const save = useAction(async (preferences) => {
    await api.put(`/me/preferences${query}`, preferences)
    await refresh()
  })
  const remove = useAction(async (id) => {
    await api.delete(`/me/preferences/${id}`)
    await refresh()
  })
  const confirm = useAction(async () => {
    await api.put(`/me/preferences${query}`, drafts)
    setDrafts([])
    await refresh()
  })

  // With a trip, the API also returns the permanent preferences. They are edited in the profile.
  const saved = data?.filter((p) => p.trip_id === tripId) ?? []
  const change = (index, update) =>
    setDrafts(drafts.map((d, i) => (i === index ? { ...d, ...update } : d)))

  return (
    <div className="stack">
      <Describe onDrafts={setDrafts} />
      {drafts.length > 0 && (
        <div className="drafts">
          <h3>Is this right?</h3>
          <p className="muted">Correct anything the AI misunderstood. Nothing is saved yet.</p>
          <PreferenceRows
            items={drafts}
            onChange={(index, update) => change(index, update)}
            onRemove={(index) => setDrafts(drafts.filter((_, i) => i !== index))}
          />
          <Problem error={confirm.error} />
          <div className="actions">
            <button type="button" onClick={confirm.run} disabled={confirm.busy}>
              Save preferences
            </button>
            <button type="button" className="secondary" onClick={() => setDrafts([])}>
              Discard
            </button>
          </div>
        </div>
      )}

      <Problem error={error ?? save.error ?? remove.error} />
      {loading && <Loading />}
      {data && saved.length === 0 && drafts.length === 0 && (
        <p className="muted">Nothing saved yet.</p>
      )}
      {saved.length > 0 && (
        <PreferenceRows
          items={saved}
          disabled={save.busy || remove.busy}
          onChange={(index, update) => save.run([{ ...toInput(saved[index]), ...update }])}
          onRemove={(index) => remove.run(saved[index].id)}
        />
      )}
      <AddOne onAdd={(preference) => save.run([preference])} busy={save.busy} />
    </div>
  )
}

function toInput({ category, value, sentiment, weight, is_hard }) {
  return { category, value, sentiment, weight, is_hard }
}

function Describe({ onDrafts }) {
  const [text, setText] = useState('')
  const [nothingFound, setNothingFound] = useState(false)
  const analyze = useAction(async () => {
    const drafts = await api.post('/me/preferences/analyze', { text })
    setNothingFound(drafts.length === 0)
    onDrafts(drafts)
    if (drafts.length > 0) setText('')
  })

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        analyze.run()
      }}
    >
      <label>
        Describe what you like in your own words
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="I love quiet beaches and local food. I am vegetarian and I hate crowds."
          maxLength={2000}
          required
        />
      </label>
      <Problem error={analyze.error} />
      {nothingFound && <p className="muted">No preferences found. Try adding more detail.</p>}
      <button type="submit" disabled={analyze.busy || !text.trim()}>
        {analyze.busy ? 'Reading…' : 'Find my preferences'}
      </button>
    </form>
  )
}

function PreferenceRows({ items, onChange, onRemove, disabled = false }) {
  const { preferenceName } = useCatalogue()
  return (
    <ul className="rows">
      {items.map((item, index) => {
        const name = preferenceName(item)
        return (
          <li key={`${item.category}-${item.value}`} className="preference">
            <span className="preference-name">
              {name} <span className="muted">{item.category}</span>
            </span>
            <select
              aria-label={`Like or avoid ${name}`}
              value={item.sentiment}
              disabled={disabled}
              onChange={(event) => onChange(index, { sentiment: event.target.value })}
            >
              <option value="like">Like</option>
              <option value="dislike">Avoid</option>
            </select>
            <select
              aria-label={`Importance of ${name}`}
              value={item.weight}
              disabled={disabled}
              onChange={(event) => onChange(index, { weight: Number(event.target.value) })}
            >
              {IMPORTANCE.map((label, i) => (
                <option key={label} value={i + 1}>
                  {label}
                </option>
              ))}
            </select>
            <label className="check">
              <input
                type="checkbox"
                checked={item.is_hard}
                disabled={disabled}
                onChange={(event) => onChange(index, { is_hard: event.target.checked })}
              />
              Must
            </label>
            <button
              type="button"
              className="link"
              aria-label={`Remove ${name}`}
              disabled={disabled}
              onClick={() => onRemove(index)}
            >
              Remove
            </button>
          </li>
        )
      })}
    </ul>
  )
}

/** Works without the AI, for example when Gemini is not available. */
function AddOne({ onAdd, busy }) {
  const { options, preferenceName } = useCatalogue()
  const [category, setCategory] = useState('activity')

  function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    onAdd({
      category,
      value: form.get('value').trim(),
      sentiment: form.get('sentiment'),
      weight: 3,
      is_hard: false,
    })
  }

  return (
    <details>
      <summary>Add one yourself</summary>
      <form className="inline-form" onSubmit={submit}>
        <label>
          Category
          <select value={category} onChange={(event) => setCategory(event.target.value)}>
            {CATEGORIES.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Preference
          {options[category] ? (
            <select name="value" key={category}>
              {options[category].map((value) => (
                <option key={value} value={value}>
                  {category === 'destination' ? preferenceName({ category, value }) : words(value)}
                </option>
              ))}
            </select>
          ) : (
            <input name="value" key={category} maxLength={200} required />
          )}
        </label>
        <label>
          I
          <select name="sentiment">
            <option value="like">like it</option>
            <option value="dislike">avoid it</option>
          </select>
        </label>
        <button type="submit" className="secondary" disabled={busy}>
          Add
        </button>
      </form>
    </details>
  )
}
