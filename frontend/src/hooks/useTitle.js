import { useEffect } from 'react'

/** The name of the browser tab. It also tells screen reader users which page has opened. */
export function useTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} | Grouvia` : 'Grouvia'
  }, [title])
}
