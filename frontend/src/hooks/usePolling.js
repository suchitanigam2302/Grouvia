import { useEffect, useRef } from 'react'

/** Calls `refresh` again and again. It waits for each answer, so slow requests never pile up. */
export function usePolling(refresh, interval) {
  const saved = useRef(refresh)
  useEffect(() => {
    saved.current = refresh
  })

  useEffect(() => {
    let timer
    let stopped = false
    async function tick() {
      if (!document.hidden) await saved.current() // no requests from a background tab
      if (!stopped) timer = setTimeout(tick, interval)
    }
    timer = setTimeout(tick, interval)
    return () => {
      stopped = true
      clearTimeout(timer)
    }
  }, [interval])
}
