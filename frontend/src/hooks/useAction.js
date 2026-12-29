import { useState } from 'react'

/** Wraps something the user does: blocks double clicks and catches the error for display. */
export function useAction(action) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  async function run(...args) {
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      await action(...args)
    } catch (problem) {
      setError(problem)
    } finally {
      setBusy(false)
    }
  }
  return { run, busy, error }
}
