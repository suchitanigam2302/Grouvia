import { createContext, use, useEffect, useState } from 'react'

import { SESSION_EXPIRED, api, tokenStore } from '../api/client'

const AuthContext = createContext(null)
export const useAuth = () => use(AuthContext)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(() => tokenStore.get() !== null)
  const [error, setError] = useState(null)

  // After a page reload the token is still there, but we must ask who it belongs to.
  useEffect(() => {
    if (!tokenStore.get()) return
    api
      .get('/auth/me')
      .then(setUser)
      .catch((problem) => {
        if (problem.status !== 401) setError(problem) // a 401 simply means: log in again
      })
      .finally(() => setChecking(false))
  }, [])

  useEffect(() => {
    const forget = () => setUser(null)
    window.addEventListener(SESSION_EXPIRED, forget)
    return () => window.removeEventListener(SESSION_EXPIRED, forget)
  }, [])

  function login(email, password) {
    // The OAuth2 standard sends a form and calls the email "username".
    return enter('/auth/login', new URLSearchParams({ username: email, password }))
  }

  /** The password is only needed to connect Google to an account that already has one. */
  const loginWithGoogle = (credential, password) => enter('/auth/google', { credential, password })

  async function enter(path, body) {
    const { access_token: token } = await api.post(path, body)
    tokenStore.set(token)
    setUser(await api.get('/auth/me'))
    setError(null)
  }

  function logout() {
    tokenStore.clear()
    setUser(null)
  }

  const value = { user, checking, error, login, loginWithGoogle, logout }
  return <AuthContext value={value}>{children}</AuthContext>
}
