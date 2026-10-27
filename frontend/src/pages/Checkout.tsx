import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, Clock3, CreditCard, ShieldCheck } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../lib/api'
import { dateTime, message, money, seatNames } from '../lib/format'
import { ErrorMessage, Loading } from '../components/ui'
import type { Hold, Show } from '../types'

export default function Checkout() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [hold, setHold] = useState<Hold | null>(null)
  const [show, setShow] = useState<Show | null>(null)
  const [remaining, setRemaining] = useState(0)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [outcome, setOutcome] = useState<'success' | 'failed'>('success')
  const attempt = useRef<{ key: string; outcome: 'success' | 'failed' } | null>(null)
  const inFlight = useRef(false)
  useEffect(() => {
    let alive = true
    let interval: ReturnType<typeof setInterval>
    api
      .hold(id)
      .then(async (hold) => {
        const show = await api.show(hold.show_id)
        if (!alive) return
        setHold(hold)
        setShow(show)
        const duration = new Date(hold.expires_at).getTime() - new Date(hold.server_now).getTime()
        const deadline = performance.now() + duration
        const tick = () =>
          setRemaining(Math.max(0, Math.floor((deadline - performance.now()) / 1000)))
        tick()
        interval = setInterval(tick, 500)
      })
      .catch((e) => {
        if (alive) setError(message(e))
      })
    return () => {
      alive = false
      clearInterval(interval)
    }
  }, [id])
  async function pay() {
    if (inFlight.current) return
    inFlight.current = true
    setBusy(true)
    setError('')
    // Keep the attempt after a network error: the server may have committed it.
    if (!attempt.current) attempt.current = { key: crypto.randomUUID(), outcome }
    try {
      const result = await api.confirm(id, attempt.current.key, attempt.current.outcome)
      attempt.current = null
      if (result.outcome === 'failed')
        setError(
          'The simulated payment failed. Your seats are still held until the timer runs out. Try another attempt.',
        )
      else navigate(`/bookings/${result.booking_id}?confirmed=1`, { replace: true })
    } catch (e) {
      setError(message(e))
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }
  if (!hold || !show) return error ? <ErrorMessage>{error}</ErrorMessage> : <Loading />
  const expired = hold.status !== 'active' || remaining <= 0
  return (
    <div className="page narrow">
      <Link className="back" to={`/shows/${hold.show_id}/seats`}>
        <ArrowLeft size={16} /> Back to seats
      </Link>
      <div className="page-heading">
        <div>
          <div className="eyebrow muted">02 / MAKE IT OFFICIAL</div>
          <h1>You’re almost there.</h1>
          <p>One last look before a great night.</p>
        </div>
        <span className={`countdown ${remaining < 60 ? 'urgent' : ''}`}>
          <Clock3 size={19} />
          {Math.floor(remaining / 60)}:{String(remaining % 60).padStart(2, '0')} left
        </span>
      </div>
      <ErrorMessage>{error}</ErrorMessage>
      {expired && (
        <div className="notice error">
          {hold.status === 'confirmed'
            ? 'This reservation has already been confirmed. Find it in your bookings.'
            : 'Your reservation has expired. Please choose your seats again.'}{' '}
          <Link to={hold.status === 'confirmed' ? '/bookings' : `/shows/${hold.show_id}/seats`}>
            Continue
          </Link>
        </div>
      )}
      <div className="booking-layout">
        <section className="panel checkout-panel">
          <span className="category">RESERVATION SUMMARY</span>
          <h2>{show.event_title}</h2>
          <p>{dateTime(show.starts_at)}</p>
          <p>
            {show.venue_name} · {show.city}
          </p>
          <div className="ticket-divider" />
          <div className="summary-line">
            <span>Your seats</span>
            <strong>{seatNames(hold.seats)}</strong>
          </div>
          {hold.seats.map((seat) => (
            <div className="summary-line" key={seat.id}>
              <span>
                {seat.row_label}
                {seat.number} · {seat.section}
              </span>
              <strong>{money(seat.price)}</strong>
            </div>
          ))}
          <div className="policy">
            <ShieldCheck size={20} />
            <div>
              <strong>A change of plans?</strong>
              <p>
                Cancel up to 2 hours before the show for a full simulated refund. After that,
                bookings are final.
              </p>
            </div>
          </div>
        </section>
        <aside className="panel order-summary">
          <CreditCard size={28} />
          <h2>Just a rehearsal.</h2>
          <p className="fine-print">
            This is a simulated checkout. No card details or real money needed.
          </p>
          <fieldset disabled={busy || expired || !!attempt.current}>
            <legend>Payment result</legend>
            <label className="radio-label">
              <input
                type="radio"
                name="outcome"
                checked={outcome === 'success'}
                onChange={() => setOutcome('success')}
              />{' '}
              Successful payment
            </label>
            <label className="radio-label">
              <input
                type="radio"
                name="outcome"
                checked={outcome === 'failed'}
                onChange={() => setOutcome('failed')}
              />{' '}
              Failed payment
            </label>
          </fieldset>
          <div className="summary-total">
            <span>Total</span>
            <strong>{money(hold.total_amount)}</strong>
          </div>
          <button className="btn primary full" onClick={pay} disabled={busy || expired}>
            {busy ? 'Confirming…' : attempt.current ? 'Retry same payment' : 'Confirm booking'}
            <ArrowRight size={18} />
          </button>
          <p className="fine-print">
            Your booking is confirmed only after the server accepts payment.
          </p>
        </aside>
      </div>
    </div>
  )
}
