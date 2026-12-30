import { Link, Navigate, useLocation } from 'react-router-dom'

import { AuthScene } from '../components/AuthScene'
import { Problem } from '../components/Feedback'
import { IconField } from '../components/IconField'
import { useAuth } from '../context/AuthContext'
import { useAction } from '../hooks/useAction'

export function Login() {
  const { user, login } = useAuth()
  const location = useLocation()
  const submit = useAction((form) => login(form.get('email'), form.get('password')))
  if (user) return <Navigate to={location.state?.from ?? '/'} replace />

  return (
    <AuthScene
      title="Welcome back"
      intro="Your agent speaks for you, so the group can agree on one trip."
    >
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
        <Problem error={submit.error} />
        <button type="submit" disabled={submit.busy}>
          Log in
        </button>
      </form>
      <p className="auth-switch">
        New here? <Link to="/register">Create an account</Link>
      </p>
    </AuthScene>
  )
}
