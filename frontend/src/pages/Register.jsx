import { Link, Navigate, useLocation } from 'react-router-dom'

import { api } from '../api/client'
import { AuthScene } from '../components/AuthScene'
import { Problem } from '../components/Feedback'
import { GoogleLogin } from '../components/GoogleLogin'
import { IconField } from '../components/IconField'
import { useAuth } from '../context/AuthContext'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'

export function Register() {
  const { user, login } = useAuth()
  const location = useLocation()
  const options = useApi('/auth/options')
  const submit = useAction(async (form) => {
    const { name, email, password } = Object.fromEntries(form)
    await api.post('/auth/register', { name, email, password })
    await login(email, password)
  })
  // A new agent knows nothing yet, so start with the preferences.
  if (user) return <Navigate to={location.state?.from ?? '/profile'} replace />

  return (
    <AuthScene
      title="Create your account"
      intro="You also get a personal travel agent that learns what you like."
    >
      <form
        onSubmit={(event) => {
          event.preventDefault()
          submit.run(new FormData(event.currentTarget))
        }}
      >
        <IconField
          label="Name"
          icon="user"
          name="name"
          autoComplete="name"
          maxLength={100}
          required
        />
        <IconField
          label="Email"
          icon="mail"
          name="email"
          type="email"
          autoComplete="username"
          defaultValue={location.state?.email}
          required
        />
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
          Create account
        </button>
      </form>
      <GoogleLogin clientId={options.data?.google_client_id} />
      <p className="auth-switch">
        Already registered?{' '}
        <Link to="/login" state={location.state}>
          Log in
        </Link>
      </p>
    </AuthScene>
  )
}
