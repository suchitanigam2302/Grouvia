import { Link, Navigate, useLocation } from 'react-router-dom'

import { Problem } from '../components/Feedback'
import { useAuth } from '../context/AuthContext'
import { useAction } from '../hooks/useAction'

export function Login() {
  const { user, login } = useAuth()
  const location = useLocation()
  const submit = useAction((form) => login(form.get('email'), form.get('password')))
  if (user) return <Navigate to={location.state?.from ?? '/'} replace />

  return (
    <main className="auth">
      <h1>TravelSync AI</h1>
      <p>Your agent speaks for you, so the group can agree on one trip.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          submit.run(new FormData(event.currentTarget))
        }}
      >
        <label>
          Email
          <input name="email" type="email" autoComplete="username" required />
        </label>
        <label>
          Password
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        <Problem error={submit.error} />
        <button type="submit" disabled={submit.busy}>
          Log in
        </button>
      </form>
      <p>
        New here? <Link to="/register">Create an account</Link>
      </p>
    </main>
  )
}
