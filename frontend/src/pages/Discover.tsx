import { useEffect, useState } from 'react'
import { ArrowDown, ArrowUpRight, Search, SlidersHorizontal, Sparkles, X } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../lib/api'
import { message } from '../lib/format'
import { Empty, ErrorMessage, EventCard, Loading } from '../components/ui'
import { categories, type Event, type Page, type Venue } from '../types'

export default function Discover() {
  const [params, setParams] = useSearchParams()
  const [events, setEvents] = useState<Page<Event> | null>(null)
  const [venues, setVenues] = useState<Venue[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState(params.get('search') || '')
  useEffect(() => {
    api
      .venues()
      .then(setVenues)
      .catch(() => {})
  }, [])
  useEffect(() => {
    let alive = true
    let inFlight = false
    setLoading(true)
    setError('')
    const load = () => {
      if (inFlight) return
      inFlight = true
      api
        .events(params)
        .then((data) => {
          if (alive) {
            setEvents(data)
            setError('')
          }
        })
        .catch((e) => {
          if (alive) setError(message(e))
        })
        .finally(() => {
          inFlight = false
          if (alive) setLoading(false)
        })
    }
    load()
    const timer = setInterval(load, 15000)
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [params])
  function filter(key: string, value: string) {
    const next = new URLSearchParams(params)
    next.delete('page')
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next)
  }
  function jump() {
    document.getElementById('browse')?.scrollIntoView({ behavior: 'smooth' })
  }
  return (
    <>
      <section className="hero">
        <div className="hero-copy">
          <div className="eyebrow">
            <span className="live-dot" /> GOOD PLANS START HERE
          </div>
          <h1>
            Less scrolling.
            <br />
            More <span>being there.</span>
          </h1>
          <p>
            The gig you’ll talk about. The laugh you needed.
            <br className="desktop" /> Find your next “you had to be there.”
          </p>
          <button className="btn dark" onClick={jump}>
            Find your next plan <ArrowUpRight size={19} />
          </button>
          <div className="hero-foot">
            <span className="mini-avatars">
              <b>A</b>
              <b>S</b>
              <b>R</b>
            </span>
            <span>A little spontaneity looks good on you.</span>
          </div>
        </div>
        <div className="hero-art" aria-hidden="true">
          <span className="art-label">
            YOUR NEXT
            <br />
            GREAT STORY
          </span>
          <div className="hero-ticket">
            <span>ADMIT ONE / GOOD TIMES</span>
            <div className="ticket-sun">✳</div>
            <strong>
              GO
              <br />
              MAKE A<br />
              <i>MEMORY.</i>
            </strong>
            <div className="ticket-tear" />
            <div className="barcode" />
            <span>THIS IS YOUR SIGN TO GO ↗</span>
          </div>
          <span className="floating-note">
            offline is
            <br />
            <i>the new online.</i>
          </span>
          <span className="art-star">✳</span>
        </div>
      </section>
      <div className="ticker">
        <span>
          <Sparkles size={16} /> A front-row feeling.
        </span>
        <span>Music that stays with you.</span>
        <span>Big laughs. Better company.</span>
        <span>
          Make room for a good night. <ArrowUpRight size={16} />
        </span>
      </div>
      <section id="browse" className="browse">
        <div className="section-heading">
          <div>
            <div className="eyebrow muted">OUT OF THE ORDINARY</div>
            <h2>What’s your scene?</h2>
          </div>
          <span className="section-caption">
            One ticket. A whole new story. <ArrowDown size={16} />
          </span>
        </div>
        <div className="browse-toolbar">
          <div className="category-tabs" aria-label="Event category">
            {['All events', ...categories].map((c) => (
              <button
                key={c}
                className={(params.get('category') || 'All events') === c ? 'active' : ''}
                onClick={() => filter('category', c === 'All events' ? '' : c)}
              >
                {c}
              </button>
            ))}
          </div>
          <form
            className="search-box"
            onSubmit={(e) => {
              e.preventDefault()
              filter('search', search)
            }}
          >
            <Search size={17} />
            <input
              aria-label="Search events"
              placeholder="Find something good…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <button type="submit" aria-label="Search">
              <ArrowUpRight size={18} />
            </button>
          </form>
        </div>
        <div className="filter-row">
          <span>
            <SlidersHorizontal size={15} /> A little more specific
          </span>
          <select
            aria-label="Venue"
            value={params.get('venue_id') || ''}
            onChange={(e) => filter('venue_id', e.target.value)}
          >
            <option value="">All venues</option>
            {venues.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name} · {v.city}
              </option>
            ))}
          </select>
          <input
            aria-label="Event date (UTC)"
            title="Filter by show date in UTC"
            type="date"
            value={params.get('day') || ''}
            onChange={(e) => filter('day', e.target.value)}
          />
          {params.size > 0 && (
            <button
              className="text-button"
              onClick={() => {
                setParams({})
                setSearch('')
              }}
            >
              <X size={14} /> Clear filters
            </button>
          )}
          <span className="result-count">
            {events?.total ?? '—'} events · updates automatically
          </span>
        </div>
        <ErrorMessage>{error}</ErrorMessage>
        {loading ? (
          <Loading />
        ) : events?.items.length ? (
          <div className="event-grid">
            {events.items.map((event) => (
              <EventCard key={event.id} event={event} />
            ))}
          </div>
        ) : (
          !error && <Empty title="No plans here just yet">Try another date, venue or search.</Empty>
        )}
        {events && events.total > events.page_size && (
          <div className="pagination">
            <button
              className="btn secondary"
              disabled={events.page === 1}
              onClick={() => {
                const n = new URLSearchParams(params)
                n.set('page', String(events.page - 1))
                setParams(n)
              }}
            >
              Previous
            </button>
            <span>Page {events.page}</span>
            <button
              className="btn secondary"
              disabled={events.page * events.page_size >= events.total}
              onClick={() => {
                const n = new URLSearchParams(params)
                n.set('page', String(events.page + 1))
                setParams(n)
              }}
            >
              Next
            </button>
          </div>
        )}
      </section>
      <section className="bottom-note">
        <span className="note-star">✳</span>
        <h2>
          Good nights don’t
          <br />
          happen in your drafts.
        </h2>
        <button onClick={jump} className="btn dark">
          Let’s make a plan <ArrowUpRight size={18} />
        </button>
      </section>
    </>
  )
}
