import { useState } from 'react'
import { Link } from 'react-router-dom'

import { api } from '../api/client'
import { AuthScene } from '../components/AuthScene'
import { Problem } from '../components/Feedback'
import { IconField } from '../components/IconField'
import { useAction } from '../hooks/useAction'

export function ForgotPassword() {
  const [sentTo, setSentTo] = useState(null)
  const submit = useAction(async (email) => {
    await api.post('/auth/forgot-password', { email })
    setSentTo(email)
  })

  return (
    <AuthScene title="New password" intro="We send you a link to choose a new one.">
      {sentTo ? (
        <p className="success" role="status">
          If {sentTo} has an account, a link is on its way. It works for 30 minutes. Check your spam
          folder too.
        </p>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            submit.run(new FormData(event.currentTarget).get('email'))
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
          <Problem error={submit.error} />
          <button type="submit" disabled={submit.busy}>
            Send link
          </button>
        </form>
      )}
      <p className="auth-switch">
        <Link to="/login">Back to log in</Link>
      </p>
    </AuthScene>
  )
}
