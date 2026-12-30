import { Link, NavLink, Navigate, Outlet, useLocation } from 'react-router-dom'

import { useAuth } from '../context/AuthContext'
import { CatalogueProvider } from '../context/CatalogueContext'
import { Scenery } from './Art'
import { Avatar } from './Avatar'
import { Loading, Problem } from './Feedback'

export function Layout() {
  const { user, checking, error, logout } = useAuth()
  const location = useLocation()
  if (checking) return <Loading />
  if (error) return <Problem error={error} />
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />

  return (
    <>
      <Scenery />
      <header className="topbar">
        <Link to="/" className="brand">
          TravelSync AI
        </Link>
        <nav aria-label="Main">
          <NavLink to="/" end>
            Trips
          </NavLink>
          <NavLink to="/profile">My profile</NavLink>
        </nav>
        <span className="who">
          <Avatar id={user.id} name={user.name} />
          {user.name}
        </span>
        <button type="button" className="link" onClick={logout}>
          Log out
        </button>
      </header>
      <main>
        <CatalogueProvider>
          <Outlet />
        </CatalogueProvider>
      </main>
    </>
  )
}
