import { Heart, Mascot, Scenery } from './Art'
import { useTitle } from '../hooks/useTitle'

/** The frame of the login and register pages: the form is the card the mascot leans on. */
export function AuthScene({ title, intro, children }) {
  useTitle(title)
  return (
    <>
      <Scenery />
      <main className="auth">
        <div className="auth-slab">
          <p className="auth-brand">Grouvia</p>
          <Heart />
          <h1>{title}</h1>
          <p>{intro}</p>
          <Mascot />
          <div className="auth-card">{children}</div>
        </div>
      </main>
    </>
  )
}
