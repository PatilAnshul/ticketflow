import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, Check, Copy, MapPin, Ticket, X } from 'lucide-react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../lib/api'
import { dateTime, message, money, seatNames } from '../lib/format'
import { Empty, ErrorMessage, Loading, Success } from '../components/ui'
import type { Booking, Page } from '../types'

export function BookingDetails() {
  const { id = '' } = useParams(),
    [params] = useSearchParams()
  const navigate = useNavigate()
  const [booking, setBooking] = useState<Booking | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [confirmCancel, setConfirmCancel] = useState(false)
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    let alive = true
    const load = () =>
      api
        .booking(id)
        .then((b) => {
          if (alive) {
            setBooking(b)
            setError('')
          }
        })
        .catch((e) => {
          if (alive) {
            setError(
              e instanceof ApiError && e.status === 404
                ? 'This booking was cancelled or removed. Check your notifications for event updates.'
                : message(e),
            )
            if (e instanceof ApiError && e.status === 404) setBooking(null)
          }
        })
    void load()
    const timer = setInterval(load, 10000)
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [id])

  async function cancel() {
    setBusy(true)
    setError('')
    try {
      const receipt = await api.cancel(id)
      navigate('/bookings', {
        replace: true,
        state: {
          notice: `${receipt.reference} cancelled and removed. Simulated refund: ${money(receipt.refund_amount)}.`,
        },
      })
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  if (!booking)
    return error ? (
      <div className="page">
        <ErrorMessage>{error}</ErrorMessage>
        <Link className="btn secondary" to="/notifications">
          View notifications
        </Link>
        <Link className="btn secondary" to="/bookings">
          My bookings
        </Link>
      </div>
    ) : (
      <Loading />
    )
  return (
    <div className="page narrow">
      <Link className="back" to="/bookings">
        <ArrowLeft size={16} /> All your bookings
      </Link>
      <ErrorMessage>{error}</ErrorMessage>
      {params.has('confirmed') && booking.status === 'confirmed' && (
        <Success>Your booking is confirmed. You’re going!</Success>
      )}
      <div className="confirmation-heading">
        <span className={`confirmation-icon ${booking.status === 'cancelled' ? 'cancelled' : ''}`}>
          {booking.status === 'confirmed' ? <Check size={32} /> : <X size={32} />}
        </span>
        <div className="eyebrow muted">
          {booking.status === 'confirmed' ? 'A GOOD NIGHT, SORTED' : 'PLANS CHANGE'}
        </div>
        <h1>{booking.status === 'confirmed' ? 'See you there.' : 'Booking cancelled.'}</h1>
        <p>
          {booking.status === 'confirmed'
            ? 'Keep this reference handy. The memories are up to you.'
            : `Your simulated refund of ${money(booking.refund_amount)} is complete.`}
        </p>
      </div>
      <section className="ticket-detail panel">
        <div className="ticket-detail-top">
          <span className="brand">
            <Ticket /> ticketflow<span className="brand-period">.</span>
          </span>
          <span className={`status status-${booking.status}`}>{booking.status}</span>
        </div>
        <h2>{booking.event_title}</h2>
        <p>{dateTime(booking.starts_at)}</p>
        <p className="metadata">
          <MapPin size={16} />
          {booking.venue_name} · {booking.city}
        </p>
        <div className="ticket-divider" />
        <div className="ticket-facts">
          <div>
            <span>SEATS</span>
            <strong>{seatNames(booking.seats)}</strong>
          </div>
          <div>
            <span>PAID</span>
            <strong>{money(booking.total_amount)}</strong>
          </div>
          <div>
            <span>BOOKING REFERENCE</span>
            <button
              className="text-button reference"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(booking.reference)
                  setCopied(true)
                } catch {
                  setError('Copy the reference shown here manually.')
                }
              }}
            >
              {booking.reference}
              <Copy size={14} />
            </button>
            {copied && <small role="status">Copied</small>}
          </div>
        </div>
        <div className="barcode wide" />
      </section>
      {booking.can_cancel && (
        <div className="cancel-box">
          {confirmCancel ? (
            <>
              <p>
                Permanently cancel and delete this booking and its payment records, releasing all{' '}
                {booking.seats.length} seats? Your full simulated refund is{' '}
                {money(booking.total_amount)}.
              </p>
              <button className="btn danger" disabled={busy} onClick={cancel}>
                {busy ? 'Cancelling…' : 'Yes, cancel booking'}
              </button>
              <button
                className="btn secondary"
                disabled={busy}
                onClick={() => setConfirmCancel(false)}
              >
                Keep my tickets
              </button>
            </>
          ) : (
            <>
              <p>
                A change of plans? Full simulated refunds are available until 2 hours before the
                show.
              </p>
              <button className="text-button" onClick={() => setConfirmCancel(true)}>
                Cancel this booking
              </button>
            </>
          )}
        </div>
      )}
      <Link className="btn dark" to="/">
        Find your next plan <ArrowRight size={18} />
      </Link>
    </div>
  )
}

export default function Bookings() {
  const location = useLocation()
  const notice = (location.state as { notice?: string } | null)?.notice
  const [data, setData] = useState<Page<Booking> | null>(null)
  const [page, setPage] = useState(1)
  const [filter, setFilter] = useState<'upcoming' | 'past' | 'all'>('upcoming')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const load = useCallback(() => {
    setLoading(true)
    setError('')
    api
      .bookings(page, filter)
      .then(setData)
      .catch((e) => setError(message(e)))
      .finally(() => setLoading(false))
  }, [page, filter])
  useEffect(() => {
    load()
    let alive = true
    const timer = setInterval(() => {
      void api
        .bookings(page, filter)
        .then((data) => {
          if (alive) setData(data)
        })
        .catch((e) => {
          if (alive) setError(message(e))
        })
    }, 10000)
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [load, page, filter])
  useEffect(() => {
    if (data && page > Math.max(1, Math.ceil(data.total / data.page_size)))
      setPage(Math.max(1, Math.ceil(data.total / data.page_size)))
  }, [data, page])
  const items = data?.items || []
  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="eyebrow muted">YOUR PLANS, ALL HERE</div>
          <h1>Something to look forward to.</h1>
          <p>Tickets, memories and the occasional change of plans.</p>
        </div>
        <Ticket size={42} className="orange" />
      </div>
      {notice && <Success>{notice}</Success>}
      <div className="category-tabs history-tabs">
        {(['upcoming', 'past', 'all'] as const).map((f) => (
          <button className={filter === f ? 'active' : ''} key={f} onClick={() => setFilter(f)}>
            {f === 'past' ? 'Past bookings' : f === 'upcoming' ? 'Coming up' : 'All bookings'}
          </button>
        ))}
      </div>
      <ErrorMessage>{error}</ErrorMessage>
      {loading ? (
        <Loading />
      ) : items.length ? (
        <div className="booking-list">
          {items.map((booking) => (
            <Link className="booking-card" to={`/bookings/${booking.id}`} key={booking.id}>
              <div className="booking-date">
                <strong>{new Date(booking.starts_at).getDate()}</strong>
                <span>
                  {new Date(booking.starts_at).toLocaleDateString('en-IN', { month: 'short' })}
                </span>
              </div>
              <div>
                <span className={`status status-${booking.status}`}>{booking.status}</span>
                <h3>{booking.event_title}</h3>
                <p>
                  {booking.venue_name} · {seatNames(booking.seats)}
                </p>
                <small>{booking.reference}</small>
              </div>
              <div className="booking-card-end">
                <strong>{money(booking.total_amount)}</strong>
                <ArrowRight size={20} />
              </div>
            </Link>
          ))}
        </div>
      ) : (
        !error && (
          <Empty title="Your next memory is waiting">
            Find an event you love and make a plan. <Link to="/">Explore events →</Link>
          </Empty>
        )
      )}
      {data && data.total > data.page_size && (
        <div className="pagination">
          <button className="btn secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>
            Previous
          </button>
          <span>Page {page}</span>
          <button
            className="btn secondary"
            disabled={page * data.page_size >= data.total}
            onClick={() => setPage(page + 1)}
          >
            Next
          </button>
        </div>
      )}
    </div>
  )
}
