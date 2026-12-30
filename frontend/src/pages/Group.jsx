import { Link, useParams } from 'react-router-dom'

import { api } from '../api/client'
import { Plane } from '../components/Art'
import { Avatar } from '../components/Avatar'
import { Loading, Problem } from '../components/Feedback'
import { PageHead } from '../components/PageHead'
import { TripList } from '../components/TripList'
import { useAuth } from '../context/AuthContext'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'

export function Group() {
  const { groupId } = useParams()
  const { user } = useAuth()
  const groups = useApi('/groups')
  const members = useApi(`/groups/${groupId}/members`)
  const trips = useApi(`/groups/${groupId}/trips`)
  const memories = useApi(`/groups/${groupId}/shared-memories`)
  const add = useAction(async (form) => {
    await api.post(`/groups/${groupId}/members`, { email: form.elements.email.value })
    form.reset()
    await members.reload()
  })

  if (members.error && !members.data) return <Problem error={members.error} />
  if (!members.data || !groups.data) return <Loading />
  const group = groups.data.find((g) => g.id === Number(groupId))
  const isOwner = members.data.some((m) => m.user_id === user.id && m.role === 'owner')
  const nameOf = (id) => members.data.find((m) => m.user_id === id)?.name

  return (
    <>
      <PageHead
        title={group?.name}
        action={
          <Link to={`/groups/${groupId}/trips/new`} className="button">
            Plan a trip
          </Link>
        }
        art={<Plane />}
      />
      <section>
        <h2>Trips</h2>
        <Problem error={trips.error} />
        {trips.data && <TripList trips={trips.data} />}
      </section>
      <section>
        <h2>Members</h2>
        <ul className="rows">
          {members.data.map((m) => (
            <li key={m.user_id}>
              <Avatar id={m.user_id} name={m.name} />
              <span className="row-title">{m.name}</span>
              {m.role === 'owner' && <span className="muted">Owner</span>}
            </li>
          ))}
        </ul>
        {isOwner ? (
          <form
            className="inline-form"
            onSubmit={(event) => {
              event.preventDefault()
              add.run(event.currentTarget)
            }}
          >
            <label>
              Add a registered member by email
              <input name="email" type="email" required />
            </label>
            <button type="submit" className="secondary" disabled={add.busy}>
              Add member
            </button>
          </form>
        ) : (
          <p className="muted">Only the owner can add members.</p>
        )}
        <Problem error={add.error} />
      </section>
      {memories.data?.length > 0 && (
        <section>
          <h2>Shared travel experiences</h2>
          <ul className="rows">
            {memories.data.map((m) => (
              <li key={`${m.user_id}-${m.content}`}>
                <Avatar id={m.user_id} name={nameOf(m.user_id)} />
                <span className="row-title">{nameOf(m.user_id)}</span>
                <span>{m.content}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}
