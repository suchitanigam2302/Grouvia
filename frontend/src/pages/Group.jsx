import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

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
  const isOwner = members.data?.some((m) => m.user_id === user.id && m.role === 'owner')
  const invitations = useApi(isOwner ? `/groups/${groupId}/invitations` : null)
  const navigate = useNavigate()
  const [invited, setInvited] = useState(null)
  const cancel = useAction(async (id) => {
    await api.delete(`/groups/${groupId}/invitations/${id}`)
    setInvited(null)
    await invitations.reload()
  })
  const remove = useAction(async (member) => {
    if (!window.confirm(leaveQuestion(member, user, members.data.length))) return
    await api.delete(`/groups/${groupId}/members/${member.user_id}`)
    if (member.user_id === user.id) navigate('/')
    else await Promise.all([members.reload(), trips.reload()])
  })
  const add = useAction(async (form) => {
    const email = form.elements.email.value
    setInvited(null)
    const { joined } = await api.post(`/groups/${groupId}/members`, { email })
    form.reset()
    if (!joined) setInvited(email)
    await Promise.all([members.reload(), invitations.reload()])
  })

  if (members.error && !members.data) return <Problem error={members.error} />
  if (!members.data || !groups.data) return <Loading />
  const group = groups.data.find((g) => g.id === Number(groupId))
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
              {(isOwner || m.user_id === user.id) && (
                <button
                  type="button"
                  className="link"
                  aria-label={m.user_id === user.id ? undefined : `Remove ${m.name}`}
                  disabled={remove.busy}
                  onClick={() => remove.run(m)}
                >
                  {m.user_id === user.id ? 'Leave group' : 'Remove'}
                </button>
              )}
            </li>
          ))}
          {invitations.data?.map((invitation) => (
            <li key={`invitation-${invitation.id}`}>
              <span className="row-title invited">{invitation.email}</span>
              <span className="badge pending">Invited</span>
              <button
                type="button"
                className="link"
                aria-label={`Cancel the invitation of ${invitation.email}`}
                disabled={cancel.busy}
                onClick={() => cancel.run(invitation.id)}
              >
                Cancel
              </button>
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
              Add a friend by email
              <input name="email" type="email" required />
            </label>
            <button type="submit" className="secondary" disabled={add.busy}>
              {add.busy ? 'Sending…' : 'Add member'}
            </button>
          </form>
        ) : (
          <p className="muted">Only the owner can add members.</p>
        )}
        {isOwner && (
          <p className="muted">
            Friends without an account get an email with a link to join. It works for 7 days.
          </p>
        )}
        {invited && (
          <p className="success" role="status">
            {invited} has no account yet, so we sent an invitation.
          </p>
        )}
        <Problem error={add.error ?? cancel.error ?? remove.error ?? invitations.error} />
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

function leaveQuestion(member, user, count) {
  if (count === 1) return 'You are the last member. Leaving deletes the group and all its trips.'
  const open = 'on trips that are not final yet'
  return member.user_id === user.id
    ? `Leave this group? Your budget and approval ${open} are removed.`
    : `Remove ${member.name}? Their budget and approval ${open} are removed.`
}
