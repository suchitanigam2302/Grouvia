import { api } from '../api/client'
import { Mascot } from '../components/Art'
import { Loading, Problem } from '../components/Feedback'
import { PageHead } from '../components/PageHead'
import { PreferenceEditor } from '../components/PreferenceEditor'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'

export function Profile() {
  return (
    <>
      <PageHead
        title="My profile"
        intro="The more your agent knows, the better it speaks for you."
        art={<Mascot />}
      />
      <section>
        <h2>What I like</h2>
        <p className="muted">Used for every trip. Members of your groups can see these.</p>
        <PreferenceEditor />
      </section>
      <section>
        <h2>What my agent remembers</h2>
        <p className="muted">
          Private. Your agent uses these experiences, but nobody else sees them unless you share
          them.
        </p>
        <Memories />
      </section>
    </>
  )
}

function Memories() {
  const { data, error, loading, reload } = useApi('/me/memories')
  const add = useAction(async (form) => {
    await api.post('/me/memories', { contents: [form.elements.memory.value] })
    form.reset()
    await reload()
  })
  const share = useAction(async (memory) => {
    await api.patch(`/me/memories/${memory.id}`, { is_shared: !memory.is_shared })
    await reload()
  })
  const forget = useAction(async (memory) => {
    if (!window.confirm(`Forget "${memory.content}"?`)) return
    await api.delete(`/me/memories/${memory.id}`)
    await reload()
  })

  return (
    <div className="stack">
      <Problem error={error ?? share.error ?? forget.error} />
      {loading && <Loading />}
      {data?.length === 0 && (
        <p className="muted">No memories yet. After a trip, your feedback becomes memories.</p>
      )}
      {data?.length > 0 && (
        <ul className="rows">
          {data.map((memory) => (
            <li key={memory.id}>
              <span className="grow">{memory.content}</span>
              <label className="check">
                <input
                  type="checkbox"
                  checked={memory.is_shared}
                  disabled={share.busy}
                  onChange={() => share.run(memory)}
                />
                Share with my groups
              </label>
              <button
                type="button"
                className="link"
                aria-label={`Forget: ${memory.content}`}
                onClick={() => forget.run(memory)}
              >
                Forget
              </button>
            </li>
          ))}
        </ul>
      )}
      <form
        className="inline-form"
        onSubmit={(event) => {
          event.preventDefault()
          add.run(event.currentTarget)
        }}
      >
        <label>
          Add a past experience
          <input name="memory" maxLength={300} placeholder="Boats make me seasick" required />
        </label>
        <button type="submit" className="secondary" disabled={add.busy}>
          Remember
        </button>
      </form>
      <Problem error={add.error} />
    </div>
  )
}
