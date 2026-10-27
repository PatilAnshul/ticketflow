import { useEffect, useState } from 'react'
import { ArrowUpRight, Bell, Menu, Ticket, X } from 'lucide-react'
import { Link, Navigate, NavLink, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './lib/auth'
import { message } from './lib/format'
import { ErrorMessage, Loading } from './components/ui'
import Discover from './pages/Discover'
import Auth from './pages/Auth'
import EventDetails from './pages/EventDetails'
import Seats from './pages/Seats'
import Checkout from './pages/Checkout'
import Bookings, { BookingDetails } from './pages/Bookings'
import Profile from './pages/Profile'
import Admin from './pages/Admin'
import Notifications from './pages/Notifications'
import { useNotifications } from './lib/notifications'

function Protected({ admin = false }: { admin?: boolean }) {
  const { user, loading } = useAuth(),
    location = useLocation()
  if (loading) return <Loading />
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />
  if (admin && user.role !== 'admin')
    return (
      <div className="page">
        <ErrorMessage>Administrator access is required.</ErrorMessage>
        <Link to="/">Back to events</Link>
      </div>
    )
  return <Outlet />
}
function Layout() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  const { user, logout, error } = useAuth()
  const { unread, latest, dismiss } = useNotifications()
  const [open, setOpen] = useState(false),
    [logoutError, setLogoutError] = useState('')
  return (
    <>
      <header className="site-header">
        <div className="header-inner">
          <Link className="brand" to="/">
            <span className="brand-icon">
              <Ticket size={22} />
            </span>
            ticketflow<span className="brand-period">.</span>
          </Link>
          <button
            className="menu-toggle icon-button"
            aria-label="Toggle navigation"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            {open ? <X /> : <Menu />}
          </button>
          <nav className={open ? 'nav open' : 'nav'} onClick={() => setOpen(false)}>
            <NavLink end to="/">
              Discover
            </NavLink>
            {user && <NavLink to="/bookings">My bookings</NavLink>}
            {user && (
              <NavLink
                to="/notifications"
                className="notification-link"
                aria-label={`Notifications${unread ? `, ${unread} unread` : ''}`}
              >
                <Bell size={18} />
                <span className="notice-link-label">Notifications</span>
                {unread > 0 && <span className="notice-count">{unread}</span>}
              </NavLink>
            )}
            {user?.role === 'admin' && <NavLink to="/admin">Dashboard</NavLink>}
            <span className="nav-divider" />
            {user ? (
              <>
                <Link className="account-link" to="/profile">
                  <span className="avatar">{user.name.charAt(0).toUpperCase()}</span>
                  {user.name.split(' ')[0]}
                </Link>
                <button
                  className="text-button"
                  onClick={() => logout().catch((e) => setLogoutError(message(e)))}
                >
                  Sign out
                </button>
              </>
            ) : (
              <>
                <Link to="/login">Sign in</Link>
                <Link className="btn dark small-btn" to="/register">
                  Get started <ArrowUpRight size={16} />
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>
      {latest && pathname !== '/notifications' && (
        <aside className="notification-toast" role="alert" aria-label="New booking notification">
          <div>
            <Bell size={19} />
            <strong>{latest.title}</strong>
            <button className="icon-button" aria-label="Dismiss notification" onClick={dismiss}>
              <X size={17} />
            </button>
          </div>
          <p>{latest.message}</p>
          <Link to="/notifications" onClick={dismiss}>
            View notifications →
          </Link>
        </aside>
      )}
      <main className="site-main">
        <ErrorMessage>{error || logoutError}</ErrorMessage>
        {user && unread > 0 && pathname !== '/notifications' && (
          <Link className="notification-banner" to="/notifications">
            <Bell size={17} />
            <span>
              {unread} unread {unread === 1 ? 'update' : 'updates'} about your events
            </span>
            <strong>View notices →</strong>
          </Link>
        )}
        <Outlet />
      </main>
      <footer className="site-footer">
        <div>
          <Link className="brand" to="/">
            ticketflow<span className="brand-period">.</span>
          </Link>
          <p>For the moments you can’t put on pause.</p>
        </div>
        <div>
          <span>Go make a memory. ↗</span>
          <small>TicketFlow · A demo with simulated payments.</small>
        </div>
      </footer>
    </>
  )
}
export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Discover />} />
        <Route path="/login" element={<Auth />} />
        <Route path="/register" element={<Auth register />} />
        <Route path="/events/:id" element={<EventDetails />} />
        <Route path="/shows/:id/seats" element={<Seats />} />
        <Route element={<Protected />}>
          <Route path="/checkout/:id" element={<Checkout />} />
          <Route path="/bookings" element={<Bookings />} />
          <Route path="/bookings/:id" element={<BookingDetails />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/notifications" element={<Notifications />} />
        </Route>
        <Route element={<Protected admin />}>
          <Route path="/admin" element={<Admin />} />
        </Route>
        <Route
          path="*"
          element={
            <div className="page state">
              <h1>This plan took a wrong turn.</h1>
              <Link className="btn primary" to="/">
                Back to events
              </Link>
            </div>
          }
        />
      </Route>
    </Routes>
  )
}
