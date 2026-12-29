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

  async function login(email, password) {
    // The OAuth2 standard sends a form and calls the email "username".
    const form = new URLSearchParams({ username: email, password })
    const { access_token: token } = await api.post('/auth/login', form)
    tokenStore.set(token)
    setUser(await api.get('/auth/me'))
    setError(null)
  }

  function logout() {
    tokenStore.clear()
    setUser(null)
  }

  return <AuthContext value={{ user, checking, error, login, logout }}>{children}</AuthContext>
}
