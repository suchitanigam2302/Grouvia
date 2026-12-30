import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { api } from '../api/client'
import { AuthScene } from '../components/AuthScene'
import { Loading, Problem } from '../components/Feedback'
import { useAuth } from '../context/AuthContext'
import { useAction } from '../hooks/useAction'

/** Opened from an invitation email. The secret part of the link is after the #. */
export function Invitation() {
  const location = useLocation()
  const token = location.hash.slice(1)
  const navigate = useNavigate()
  const { user, checking } = useAuth()
  const [invitation, setInvitation] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    api
      .post('/invitations/preview', { token: token || '-' })
      .then(setInvitation)
      .catch(setError)
  }, [token])

  const accept = useAction(async () => {
    const group = await api.post('/invitations/accept', { token })
    navigate(`/groups/${group.id}`, { replace: true })
  })

  if (error) {
    return (
      <AuthScene title="Invitation" intro="Plan one trip that suits everyone.">
        <Problem error={error} />
        <p>
          <Link to="/">Go to TravelSync AI</Link>
        </p>
      </AuthScene>
    )
  }
  if (!invitation || checking) return <Loading />

  // After the login, the visitor comes back to this page.
  const state = { from: `/invite#${token}`, email: invitation.email }
  return (
    <AuthScene
      title="You are invited"
      intro={`${invitation.invited_by} wants to plan a trip with you.`}
    >
      <p>
        Group: <strong>{invitation.group_name}</strong>
      </p>
      {user ? (
        <>
          <Problem error={accept.error} />
          <button type="button" onClick={accept.run} disabled={accept.busy}>
            Join as {user.name}
          </button>
        </>
      ) : (
        <>
          <Link to="/register" state={state} className="button">
            Create an account
          </Link>
          <Link to="/login" state={state} className="button secondary">
            I already have an account
          </Link>
        </>
      )}
    </AuthScene>
  )
}
