import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, Clock3, MapPin, RefreshCw } from 'lucide-react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { api, ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import { dateTime, message, money, seatNames } from '../lib/format'
import { ErrorMessage, Loading } from '../components/ui'
import type { Seat, Show } from '../types'

export default function Seats() {
  const { id = '' } = useParams()
  const [show, setShow] = useState<Show | null>(null)
  const [seats, setSeats] = useState<Seat[]>([])
  const [selected, setSelected] = useState<string[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [updated, setUpdated] = useState(false)
  const { user } = useAuth()
  const navigate = useNavigate(),
    location = useLocation()
  const refresh = useCallback(async () => {
    let data: Seat[]
    try {
      data = await api.seats(id)
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        setShow(null)
        setSeats([])
        setSelected([])
      }
      throw error
    }
    setSeats(data)
    setSelected((current) =>
      current.filter((id) => data.some((seat) => seat.id === id && seat.status === 'available')),
    )
    setUpdated(true)
  }, [id])
  useEffect(() => {
    let alive = true
    Promise.all([api.show(id), api.seats(id)])
      .then(([show, seats]) => {
        if (alive) {
          setShow(show)
          setSeats(seats)
        }
      })
      .catch((e) => {
        if (alive) setError(message(e))
      })
    const interval = setInterval(() => {
      if (alive) refresh().catch((e) => setError(message(e)))
    }, 5000)
    return () => {
      alive = false
      clearInterval(interval)
    }
  }, [id, refresh])
  const picked = seats.filter((seat) => selected.includes(seat.id))
  async function reserve() {
    if (!user) {
      navigate(`/login?next=${encodeURIComponent(location.pathname)}`)
      return
    }
    setBusy(true)
    setError('')
    try {
      const hold = await api.reserve(id, selected)
      navigate(`/checkout/${hold.id}`)
    } catch (e) {
      setError(message(e))
      await refresh().catch(() => {})
    } finally {
      setBusy(false)
    }
  }
  function toggle(seat: Seat) {
    setError('')
    if (selected.includes(seat.id)) setSelected(selected.filter((id) => id !== seat.id))
    else if (selected.length < 8) setSelected([...selected, seat.id])
    else setError('You can reserve up to 8 seats at a time.')
  }
  if (!show) return error ? <ErrorMessage>{error}</ErrorMessage> : <Loading />
  const rows = [...new Set(seats.map((s) => s.row_label))]
  const closed = show.status !== 'scheduled' || new Date(show.starts_at) <= new Date()
  return (
    <div className="page">
      <Link className="back" to={`/events/${show.event_id}`}>
        <ArrowLeft size={16} /> Back to event
      </Link>
      <div className="page-heading">
        <div>
          <div className="eyebrow muted">01 / CHOOSE YOUR SEATS</div>
          <h1>{show.event_title}</h1>
          <p className="metadata">
            <MapPin size={16} /> {show.venue_name}, {show.city} <span>·</span>{' '}
            {dateTime(show.starts_at)}
          </p>
        </div>
        <span className="pill">
          <span className="live-dot" /> {updated ? 'Availability updated' : 'Live availability'}
        </span>
      </div>
      <ErrorMessage>
        {error || (closed ? 'Reservations are closed for this show.' : '')}
      </ErrorMessage>
      <div className="booking-layout">
        <section className="panel seat-panel">
          <div className="seat-panel-heading">
            <h3>A good view starts here.</h3>
            <button
              className="icon-button"
              aria-label="Refresh seats"
              onClick={() => refresh().catch((e) => setError(message(e)))}
            >
              <RefreshCw size={17} />
            </button>
          </div>
          <div className="stage">THE STAGE / ALL EYES THIS WAY</div>
          <div className="seat-scroll">
            <div className="seat-map">
              {rows.map((row) => (
                <div className="seat-row" key={row}>
                  <span className="row-label">{row}</span>
                  {seats
                    .filter((s) => s.row_label === row)
                    .map((seat) => (
                      <button
                        key={seat.id}
                        title={`${seat.row_label}${seat.number} · ${seat.section} · ${money(seat.price)}`}
                        aria-label={`Seat ${seat.row_label}${seat.number}, ${money(seat.price)}, ${seat.status}`}
                        aria-pressed={selected.includes(seat.id)}
                        disabled={seat.status !== 'available' || closed}
                        onClick={() => toggle(seat)}
                        className={`seat seat-${seat.status} ${selected.includes(seat.id) ? 'seat-selected' : ''}`}
                      >
                        {seat.number}
                      </button>
                    ))}
                  <span className="row-label end">{row}</span>
                </div>
              ))}
            </div>
          </div>
          <div className="seat-legend">
            {['available', 'selected', 'held', 'booked'].map((s) => (
              <span key={s}>
                <i className={`seat-${s}`} />
                {s === 'held' ? 'Temporarily held' : s}
              </span>
            ))}
          </div>
          <p className="fine-print">
            Up to 8 seats per reservation. Prices are shown when you hover or focus a seat.
          </p>
        </section>
        <aside className="panel order-summary">
          <div className="eyebrow muted">YOUR NIGHT OUT</div>
          <h2>Make it yours.</h2>
          <div className="summary-line">
            <span>Seats</span>
            <strong>{picked.length ? seatNames(picked) : 'Pick your favourites'}</strong>
          </div>
          {picked.map((seat) => (
            <div className="summary-line" key={seat.id}>
              <span>
                {seat.row_label}
                {seat.number} · {seat.section}
              </span>
              <strong>{money(seat.price)}</strong>
            </div>
          ))}
          <div className="summary-total">
            <span>Total</span>
            <strong>{money(picked.reduce((n, s) => n + s.price, 0))}</strong>
          </div>
          <p className="fine-print">No extra fees. What you see is what you pay.</p>
          <button
            className="btn primary full"
            disabled={busy || !selected.length || closed}
            onClick={reserve}
          >
            {busy ? 'Reserving…' : user ? 'Reserve & continue' : 'Sign in to reserve'}
            <ArrowRight size={17} />
          </button>
          <div className="hold-note">
            <Clock3 size={18} />
            <p>Your seats are held for 5 minutes once reserved. You’ll have time to review.</p>
          </div>
        </aside>
      </div>
    </div>
  )
}
