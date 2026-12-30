import { Suitcase } from './Art'

export function Loading({ children = 'Loading…' }) {
  return (
    <p className="loading" role="status">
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
      <Suitcase />
      <h2>{title}</h2>
      {children}
    </div>
  )
}
