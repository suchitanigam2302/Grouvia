import { Link, Navigate } from 'react-router-dom'

import { api } from '../api/client'
import { Problem } from '../components/Feedback'
import { useAuth } from '../context/AuthContext'
import { useAction } from '../hooks/useAction'

export function Register() {
  const { user, login } = useAuth()
  const submit = useAction(async (form) => {
    const { name, email, password } = Object.fromEntries(form)
    await api.post('/auth/register', { name, email, password })
    await login(email, password)
  })
  // A new agent knows nothing yet, so start with the preferences.
  if (user) return <Navigate to="/profile" replace />

  return (
    <main className="auth">
      <h1>Create your account</h1>
      <p>You also get a personal travel agent that learns what you like.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          submit.run(new FormData(event.currentTarget))
        }}
      >
        <label>
          Name
          <input name="name" autoComplete="name" maxLength={100} required />
        </label>
        <label>
          Email
          <input name="email" type="email" autoComplete="username" required />
        </label>
        <label>
          Password (at least 8 characters)
          <input
            name="password"
            type="password"
            autoComplete="new-password"
            minLength={8}
            maxLength={128}
            required
          />
        </label>
        <Problem error={submit.error} />
        <button type="submit" disabled={submit.busy}>
          Create account
        </button>
      </form>
      <p>
        Already registered? <Link to="/login">Log in</Link>
      </p>
    </main>
  )
}
