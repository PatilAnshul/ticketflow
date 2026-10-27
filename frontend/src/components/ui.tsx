import { ArrowRight, CalendarDays, Check, MapPin, Ticket, TriangleAlert } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { ReactNode } from 'react'
import type { Event } from '../types'
import { money, shortDate } from '../lib/format'

export function Loading() {
  return (
    <div className="state" role="status">
      <span className="spinner" /> Getting things ready…
    </div>
  )
}
export function ErrorMessage({ children }: { children: ReactNode }) {
  return children ? (
    <div className="notice error" role="alert">
      <TriangleAlert size={18} />
      <span>{children}</span>
    </div>
  ) : null
}
export function Empty({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="state empty">
      <Ticket size={36} />
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  )
}
export function Success({ children }: { children: ReactNode }) {
  return (
    <div className="notice success" role="status">
      <Check size={18} />
      {children}
    </div>
  )
}
export function Poster({ event, large = false }: { event: Event; large?: boolean }) {
  return (
    <div className={`poster poster-${event.category.toLowerCase()} ${large ? 'poster-large' : ''}`}>
      {event.image_url ? (
        <img
          src={event.image_url}
          alt=""
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={(e) => {
            e.currentTarget.style.display = 'none'
          }}
        />
      ) : null}
      <div className="poster-orbit" />
      <div className="poster-pattern" />
      <span className="poster-kicker">TICKETFLOW PRESENTS</span>
      <div className="poster-type">
        {event.title.split(' ').map((word, i) => (
          <span key={i}>{word} </span>
        ))}
      </div>
      <span className="poster-foot">{event.category.toUpperCase()} / LIVE A LITTLE</span>
      <span className="poster-arrow">↗</span>
    </div>
  )
}
export function EventCard({ event }: { event: Event }) {
  return (
    <Link className="event-card" to={`/events/${event.id}`}>
      <div className="card-image">
        <Poster event={event} />
        <span className="date-stamp">
          {event.next_show ? shortDate(event.next_show) : 'COMING SOON'}
        </span>
      </div>
      <div className="card-body">
        <span className={`category category-${event.category.toLowerCase()}`}>
          {event.category}
        </span>
        {event.is_generated && <span className="fresh-pick">Fresh pick</span>}
        <h3>{event.title}</h3>
        <p>
          <CalendarDays size={14} />
          {event.duration_minutes} min <span className="dot">·</span> <MapPin size={14} /> See
          venues
        </p>
        <div className="card-bottom">
          <strong>
            {event.min_price !== null ? (
              <>
                {money(event.min_price)} <small>onwards</small>
              </>
            ) : (
              'Dates coming soon'
            )}
          </strong>
          <span className="round-arrow">
            <ArrowRight size={18} />
          </span>
        </div>
      </div>
    </Link>
  )
}
