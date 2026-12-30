import { Link, Navigate, useLocation } from 'react-router-dom'

import { AuthScene } from '../components/AuthScene'
import { Problem } from '../components/Feedback'
import { GoogleLogin } from '../components/GoogleLogin'
import { IconField } from '../components/IconField'
import { useAuth } from '../context/AuthContext'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'

export function Login() {
  const { user, login } = useAuth()
  const location = useLocation()
  const options = useApi('/auth/options')
  const submit = useAction((form) => login(form.get('email'), form.get('password')))
  if (user) return <Navigate to={location.state?.from ?? '/'} replace />

  return (
    <AuthScene
      title="Welcome back"
      intro="Your agent speaks for you, so the group can agree on one trip."
    >
      {location.state?.passwordChanged && (
        <p className="success">Your new password is saved. Log in with it.</p>
      )}
      <form
        onSubmit={(event) => {
          event.preventDefault()
          submit.run(new FormData(event.currentTarget))
        }}
      >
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
          label="Password"
          icon="lock"
          name="password"
          type="password"
          autoComplete="current-password"
          required
        />
        {options.data?.password_reset && (
          <Link to="/forgot-password" className="forgot">
            Forgot password?
          </Link>
        )}
        <Problem error={submit.error} />
        <button type="submit" disabled={submit.busy}>
          Log in
        </button>
      </form>
      <GoogleLogin clientId={options.data?.google_client_id} />
      <p className="auth-switch">
        New here?{' '}
        <Link to="/register" state={location.state}>
          Create an account
        </Link>
      </p>
    </AuthScene>
  )
}
