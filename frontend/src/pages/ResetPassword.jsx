import { Link, useLocation, useNavigate } from 'react-router-dom'

import { api } from '../api/client'
import { AuthScene } from '../components/AuthScene'
import { Problem } from '../components/Feedback'
import { IconField } from '../components/IconField'
import { useAuth } from '../context/AuthContext'
import { useAction } from '../hooks/useAction'

/** Opened from the email. The secret part of the link is after the #. */
export function ResetPassword() {
  const token = useLocation().hash.slice(1)
  const navigate = useNavigate()
  const { logout } = useAuth()
  const submit = useAction(async (password) => {
    await api.post('/auth/reset-password', { token, password })
    logout() // the server ended every login of this account
    navigate('/login', { replace: true, state: { passwordChanged: true } })
  })

  return (
    <AuthScene title="New password" intro="Choose one that you do not use anywhere else.">
      {token ? (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            submit.run(new FormData(event.currentTarget).get('password'))
          }}
        >
          <IconField
            label="Password (at least 8 characters)"
            icon="lock"
            name="password"
            type="password"
            autoComplete="new-password"
            minLength={8}
            maxLength={128}
            required
          />
          <Problem error={submit.error} />
          <button type="submit" disabled={submit.busy}>
            Save password
          </button>
        </form>
      ) : (
        <p className="problem">This link is not complete. Open it from the email again.</p>
      )}
      <p className="auth-switch">
        <Link to="/forgot-password">Ask for a new link</Link>
      </p>
    </AuthScene>
  )
}
