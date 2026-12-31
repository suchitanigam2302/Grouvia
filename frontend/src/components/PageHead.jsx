import { useTitle } from '../hooks/useTitle'

/** The card at the top of a page: title, one line of text, an action and a drawing. */
export function PageHead({ title, intro, before, action, art }) {
  useTitle(title)
  return (
    <header className="hero">
      <div className="hero-text">
        {before}
        <h1>{title}</h1>
        {intro && <p>{intro}</p>}
        {action}
      </div>
      {art}
    </header>
  )
}
