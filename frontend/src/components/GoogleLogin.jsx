import { useEffect, useEffectEvent, useRef, useState } from 'react'

import { useAuth } from '../context/AuthContext'
import { useAction } from '../hooks/useAction'
import { Problem } from './Feedback'
import { IconField } from './IconField'

const SCRIPT = 'https://accounts.google.com/gsi/client'
let loading = null

/** Google requires its own script and button. It is loaded once, on the login pages only. */
function loadGoogle() {
  loading ??= new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = SCRIPT
    script.async = true
    script.onload = () => resolve(window.google.accounts.id)
    script.onerror = () => {
      loading = null // try again on the next visit
      script.remove()
      reject(new Error('Google login could not be loaded. Use your email and password.'))
    }
    document.head.append(script)
  })
  return loading
}

/** Shows nothing when the server has no Google client ID. */
export function GoogleLogin({ clientId }) {
  const { loginWithGoogle } = useAuth()
  const place = useRef(null)
  const [loadError, setLoadError] = useState(null)
  const [toConnect, setToConnect] = useState(null)

  const enter = useAction(async (credential, password) => {
    try {
      await loginWithGoogle(credential, password)
    } catch (error) {
      if (error.status !== 409) throw error
      setToConnect({ credential, message: error.message })
    }
  })
  const onCredential = useEffectEvent((response) => enter.run(response.credential))

  useEffect(() => {
    if (!clientId) return
    let left = false
    loadGoogle()
      .then((google) => {
        if (left || !place.current) return
        google.initialize({ client_id: clientId, callback: (response) => onCredential(response) })
        google.renderButton(place.current, {
          shape: 'pill',
          size: 'large',
          text: 'continue_with',
          width: Math.min(place.current.clientWidth, 400),
        })
      })
      .catch((error) => !left && setLoadError(error))
    return () => {
      left = true
    }
  }, [clientId])

  if (!clientId) return null
  return (
    <div className="google">
      <p className="divider">or</p>
      <div ref={place} className="google-button" hidden={toConnect !== null} />
      {toConnect && (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            enter.run(toConnect.credential, new FormData(event.currentTarget).get('password'))
          }}
        >
          <p>{toConnect.message}</p>
          <IconField
            label="Password of your account"
            icon="lock"
            name="password"
            type="password"
            autoComplete="current-password"
            required
          />
          <button type="submit" disabled={enter.busy}>
            Connect Google
          </button>
        </form>
      )}
      <Problem error={loadError ?? enter.error} />
    </div>
  )
}
