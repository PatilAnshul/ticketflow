import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, CalendarDays, Clock3, MapPin } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../lib/api'
import { dateTime, message, money } from '../lib/format'
import { Empty, ErrorMessage, Loading, Poster } from '../components/ui'
import type { Event, Show } from '../types'

export default function EventDetails() {
  const { id = '' } = useParams()
  const [event, setEvent] = useState<Event | null>(null)
  const [shows, setShows] = useState<Show[]>([])
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    Promise.all([api.event(id), api.shows(id)])
      .then(([event, shows]) => {
        if (alive) {
          setEvent(event)
          setShows(shows)
        }
      })
      .catch((e) => {
        if (alive) setError(message(e))
      })
    return () => {
      alive = false
    }
  }, [id])
  if (error) return <ErrorMessage>{error}</ErrorMessage>
  if (!event) return <Loading />
  const available = shows.filter(
    (s) => s.status === 'scheduled' && new Date(s.starts_at) > new Date(),
  )
  return (
    <div className="page">
      <Link to="/" className="back">
        <ArrowLeft size={16} /> Back to the good stuff
      </Link>
      <div className="detail-grid">
        <Poster event={event} large />
        <div>
          <span className="category">{event.category}</span>
          <h1 className="page-title">{event.title}</h1>
          <p className="metadata">
            <Clock3 size={17} /> {event.duration_minutes} minutes <span>·</span> {event.category}
          </p>
          <div className="prose">
            <h3>A little about the experience</h3>
            <p>{event.description}</p>
          </div>
          <div className="section-heading small">
            <h2>Pick your moment.</h2>
            <CalendarDays size={22} />
          </div>
          {available.length ? (
            <div className="show-list">
              {available.map((show) => (
                <Link className="show-option" key={show.id} to={`/shows/${show.id}/seats`}>
                  <div>
                    <strong>{dateTime(show.starts_at)}</strong>
                    <p>
                      <MapPin size={14} />
                      {show.venue_name} · {show.city}
                    </p>
                    <small>
                      {show.available_seats} of {show.total_seats} seats available
                    </small>
                  </div>
                  <div>
                    <strong>{money(show.min_price)}</strong>
                    <ArrowRight size={19} />
                  </div>
                </Link>
              ))}
            </div>
          ) : (
            <Empty title="Dates are on their way">Check back soon for the next show.</Empty>
          )}
          <p className="fine-print">
            Seat availability updates when you reserve. All payments in TicketFlow are simulated.
          </p>
        </div>
      </div>
    </div>
  )
}
