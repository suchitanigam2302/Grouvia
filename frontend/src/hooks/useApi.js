import { useCallback, useEffect, useRef, useState } from 'react'

import { api } from '../api/client'

/** Loads one GET path. Pass null to load nothing yet. */
export function useApi(path) {
  const [state, setState] = useState({ path: null, data: null, error: null })
  const latest = useRef(0)

  const reload = useCallback(async () => {
    // Answers can arrive in the wrong order. Only the newest request may change the page.
    const request = ++latest.current
    if (path === null) return
    let result
    try {
      result = { path, data: await api.get(path), error: null }
    } catch (error) {
      result = { path, error }
    }
    if (request !== latest.current) return
    // When a refresh fails, keep showing the data we already have.
    setState((old) => ({ data: old.path === path ? old.data : null, ...result }))
  }, [path])

  useEffect(() => {
    reload()
  }, [reload])

  const isCurrent = path !== null && state.path === path
  return {
    data: isCurrent ? state.data : null,
    error: isCurrent ? state.error : null,
    loading: path !== null && !isCurrent,
    reload,
  }
}
