export function Loading({ children = 'Loading…' }) {
  return (
    <p className="muted" role="status">
      {children}
    </p>
  )
}

export function Problem({ error }) {
  if (!error) return null
  return (
    <p className="problem" role="alert">
      {error.message}
    </p>
  )
}

export function Empty({ title, children }) {
  return (
    <div className="empty">
      <h2>{title}</h2>
      {children}
    </div>
  )
}
