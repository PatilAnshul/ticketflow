import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import {
  ArrowRight,
  BarChart3,
  CalendarDays,
  IndianRupee,
  MapPin,
  Pencil,
  Plus,
  Ticket,
  Trash2,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { dateTime, message, money, seatNames } from '../lib/format'
import { Empty, ErrorMessage, Loading, Success } from '../components/ui'
import GeneratorPanel from '../components/GeneratorPanel'
import { useNotifications } from '../lib/notifications'
import {
  categories,
  type Analytics,
  type Booking,
  type Event,
  type EventInput,
  type Page,
  type SeatRow,
  type Show,
  type ShowInput,
  type Venue,
} from '../types'

type Tab = 'Overview' | 'Events' | 'Venues' | 'Shows' | 'Bookings' | 'Generator'
function localDate(value: string) {
  const d = new Date(value)
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
function rowsFrom(text: string): SeatRow[] {
  return text
    .trim()
    .split('\n')
    .map((line) => {
      const [label, count, section = 'Standard'] = line.trim().split(':')
      return { label: label.toUpperCase(), count: Number(count), section }
    })
}

export default function Admin() {
  const { refresh: refreshNotifications } = useNotifications()
  const [tab, setTab] = useState<Tab>('Overview')
  const [stats, setStats] = useState<Analytics | null>(null),
    [events, setEvents] = useState<Event[]>([]),
    [venues, setVenues] = useState<Venue[]>([])
  const [shows, setShows] = useState<Show[]>([]),
    [bookings, setBookings] = useState<Page<Booking> | null>(null)
  const [error, setError] = useState(''),
    [success, setSuccess] = useState(''),
    [busy, setBusy] = useState(false),
    [loading, setLoading] = useState(true)
  const [editEvent, setEditEvent] = useState<Event | null>(null),
    [editVenue, setEditVenue] = useState<Venue | null>(null),
    [editShow, setEditShow] = useState<Show | null>(null)
  const [bookingPage, setBookingPage] = useState(1)
  const [deleteTarget, setDeleteTarget] = useState<Event | null>(null)
  const deletePrompt = useRef<HTMLElement>(null)
  const focusDeletePrompt = useCallback(() => {
    const prompt = deletePrompt.current
    if (!prompt) return
    prompt.focus({ preventScroll: true })
    prompt.scrollIntoView({
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches
        ? 'instant'
        : 'smooth',
      block: 'start',
    })
  }, [])
  useEffect(() => {
    if (deleteTarget) focusDeletePrompt()
  }, [deleteTarget, focusDeletePrompt])
  const reload = useCallback(async () => {
    const [s, e, v, b, sh] = await Promise.all([
      api.analytics(),
      api.adminEvents(),
      api.venues(),
      api.adminBookings(bookingPage),
      api.adminShows(),
    ])
    setStats(s)
    setEvents(e.items)
    setVenues(v)
    setBookings(b)
    setShows(sh)
  }, [bookingPage])
  useEffect(() => {
    reload()
      .catch((e) => setError(message(e)))
      .finally(() => setLoading(false))
    const timer = setInterval(() => {
      void reload().catch((e) => setError(message(e)))
    }, 15000)
    return () => clearInterval(timer)
  }, [reload])
  async function action(work: () => Promise<unknown>, text: string) {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      await work()
      await reload()
      setSuccess(text)
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  async function deleteSelectedEvent() {
    if (!deleteTarget) return
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const result = await api.deleteEvent(deleteTarget.id)
      if (editEvent?.id === deleteTarget.id) setEditEvent(null)
      setDeleteTarget(null)
      await Promise.all([reload(), refreshNotifications().catch(() => {})])
      setSuccess(
        `${result.event_title} deleted. ${result.bookings_removed} bookings removed; ${result.notified_customers} customers notified.`,
      )
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  function eventSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    const data: EventInput = {
      title: String(f.get('title')),
      description: String(f.get('description')),
      category: String(f.get('category')) as EventInput['category'],
      duration_minutes: Number(f.get('duration')),
      image_url: String(f.get('image_url') || ''),
      published: f.get('published') === 'on',
      expires_at: f.get('expires_at') ? new Date(String(f.get('expires_at'))).toISOString() : null,
    }
    void action(
      () => api.saveEvent(data, editEvent?.id),
      editEvent ? 'Event updated.' : 'Event created.',
    )
  }
  function venueSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    const data = {
      name: String(f.get('name')),
      city: String(f.get('city')),
      address: String(f.get('address')),
    }
    void action(
      () =>
        editVenue
          ? api.updateVenue(editVenue.id, data)
          : api.createVenue({ ...data, rows: rowsFrom(String(f.get('rows'))) }),
      editVenue ? 'Venue updated.' : 'Venue and seats created.',
    )
  }
  function showSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    let section_prices: Record<string, number> = {}
    try {
      const lines = String(f.get('section_prices') || '').trim()
      if (lines)
        section_prices = Object.fromEntries(
          lines.split('\n').map((line) => {
            const [name, amount] = line.split(':')
            if (!name || !Number.isFinite(Number(amount)))
              throw new Error('Use Section:price for each section price.')
            return [name.trim(), Math.round(Number(amount) * 100)]
          }),
        )
    } catch (e) {
      setError(message(e))
      return
    }
    const data: ShowInput = {
      event_id: String(f.get('event_id')),
      venue_id: String(f.get('venue_id')),
      starts_at: new Date(String(f.get('starts_at'))).toISOString(),
      base_price: Math.round(Number(f.get('price')) * 100),
      section_prices,
    }
    void action(
      () => api.saveShow(data, editShow?.id),
      editShow ? 'Show updated.' : 'Show and seat inventory created.',
    )
  }
  return (
    <div className="page admin-page">
      <div className="page-heading">
        <div>
          <div className="eyebrow muted">BEHIND THE GOOD TIMES</div>
          <h1>The bigger picture.</h1>
          <p>A little organisation. A lot of great experiences.</p>
        </div>
        <div className="admin-actions">
          <button
            className="btn primary small-btn"
            onClick={() => {
              setTab('Events')
              setEditEvent(null)
            }}
          >
            <Plus size={17} /> Create event
          </button>
          <span className="pill">
            <BarChart3 size={16} /> Administrator
          </span>
        </div>
      </div>
      <div className="admin-tabs category-tabs">
        {(['Overview', 'Events', 'Venues', 'Shows', 'Bookings', 'Generator'] as Tab[]).map((t) => (
          <button
            className={tab === t ? 'active' : ''}
            key={t}
            onClick={() => {
              setTab(t)
              setError('')
              setSuccess('')
            }}
          >
            {t}
          </button>
        ))}
      </div>
      <ErrorMessage>{error}</ErrorMessage>
      {success && <Success>{success}</Success>}
      {deleteTarget && (
        <section
          ref={deletePrompt}
          className="panel event-delete-confirm"
          role="alertdialog"
          tabIndex={-1}
          aria-labelledby="delete-event-title"
          aria-describedby="delete-event-description"
        >
          <h2 id="delete-event-title">Cancel and delete {deleteTarget.title}?</h2>
          <p id="delete-event-description">
            This permanently removes the event, its shows, holds, bookings and payment records.
            Affected customers will receive a notice asking them to contact the admin, with an
            apology for the inconvenience.
          </p>
          <div>
            <button className="btn danger" disabled={busy} onClick={deleteSelectedEvent}>
              {busy ? 'Deleting…' : 'Yes, cancel & delete event'}
            </button>
            <button className="btn secondary" disabled={busy} onClick={() => setDeleteTarget(null)}>
              Keep event
            </button>
          </div>
        </section>
      )}
      {loading ? (
        <Loading />
      ) : (
        <>
          {tab === 'Overview' && stats && (
            <>
              <div className="stats-grid">
                {[
                  {
                    label: 'Events / shows',
                    value: `${stats.total_events} / ${stats.total_shows}`,
                    icon: CalendarDays,
                  },
                  { label: 'Active tickets', value: stats.tickets_booked, icon: Ticket },
                  {
                    label: 'Current booking revenue',
                    value: money(stats.gross_revenue),
                    icon: IndianRupee,
                  },
                  {
                    label: 'Available seats (shown shows)',
                    value: stats.occupancy.reduce((sum, show) => sum + show.available, 0),
                    icon: Ticket,
                  },
                ].map((item) => (
                  <div className="stat-card panel" key={item.label}>
                    <item.icon size={20} />
                    <span>{item.label}</span>
                    <strong>{item.value}</strong>
                  </div>
                ))}
              </div>
              <section className="panel">
                <div className="section-heading small">
                  <h2>Every seat tells a story.</h2>
                  <span className="fine-print">Occupancy by show</span>
                </div>
                {stats.occupancy.length ? (
                  <div className="occupancy-list">
                    {stats.occupancy.map((s) => (
                      <div className="occupancy-item" key={s.show_id}>
                        <div>
                          <strong>{s.event_title}</strong>
                          <small>
                            {s.venue_name} · {dateTime(s.starts_at)}
                          </small>
                        </div>
                        <div>
                          <div
                            className="occupancy-track"
                            aria-label={`${s.booked} booked, ${s.held} held, ${s.available} available`}
                          >
                            <span
                              style={{ width: `${s.total ? (s.booked / s.total) * 100 : 0}%` }}
                            />
                            <i style={{ width: `${s.total ? (s.held / s.total) * 100 : 0}%` }} />
                          </div>
                          <small>
                            {s.booked} booked · {s.held} held · {s.available} available
                          </small>
                        </div>
                        <strong>{s.total ? Math.round((s.booked / s.total) * 100) : 0}%</strong>
                      </div>
                    ))}
                  </div>
                ) : (
                  <Empty title="Room for something great">
                    Create an event and schedule its first show.
                  </Empty>
                )}
                <p className="fine-print">
                  Totals cover records currently in the database. Deleted bookings and events no
                  longer contribute to revenue. Held seats do not count as sales.
                </p>
              </section>
            </>
          )}
          {tab === 'Events' && (
            <div className="admin-columns">
              <section className="panel">
                <div className="section-heading small">
                  <h2>{editEvent ? 'Edit event' : 'A new experience.'}</h2>
                  {editEvent && (
                    <button className="text-button" onClick={() => setEditEvent(null)}>
                      New event <Plus size={15} />
                    </button>
                  )}
                </div>
                <form key={editEvent?.id || 'new-event'} onSubmit={eventSubmit}>
                  <label>
                    Event title
                    <input name="title" required maxLength={160} defaultValue={editEvent?.title} />
                  </label>
                  <label>
                    Description
                    <textarea
                      name="description"
                      required
                      minLength={10}
                      rows={4}
                      defaultValue={editEvent?.description}
                    />
                  </label>
                  <div className="form-grid">
                    <label>
                      Category
                      <select name="category" defaultValue={editEvent?.category}>
                        {categories.map((c) => (
                          <option key={c}>{c}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Duration (minutes)
                      <input
                        name="duration"
                        type="number"
                        min={1}
                        max={1440}
                        required
                        defaultValue={editEvent?.duration_minutes || 90}
                      />
                    </label>
                  </div>
                  <label>
                    Poster image URL (optional)
                    <input
                      name="image_url"
                      type="url"
                      defaultValue={editEvent?.image_url}
                      placeholder="https://…"
                    />
                  </label>
                  <label>
                    Listing expires at (optional, local time)
                    <input
                      name="expires_at"
                      type="datetime-local"
                      disabled={editEvent?.is_generated}
                      defaultValue={editEvent?.expires_at ? localDate(editEvent.expires_at) : ''}
                    />
                    {editEvent?.is_generated && (
                      <small>This pop-up expires automatically when its show ends.</small>
                    )}
                  </label>
                  <label className="radio-label">
                    <input
                      name="published"
                      type="checkbox"
                      defaultChecked={editEvent?.published ?? true}
                    />{' '}
                    Visible in discovery
                  </label>
                  <button className="btn primary" disabled={busy}>
                    {busy ? 'Saving…' : editEvent ? 'Save event' : 'Create event'}
                    <ArrowRight size={17} />
                  </button>
                </form>
              </section>
              <section className="panel">
                <h2>Your events.</h2>
                <div className="manage-list">
                  {events.map((event) => (
                    <div className="event-management-row" key={event.id}>
                      <button className="manage-item" onClick={() => setEditEvent(event)}>
                        <div>
                          <strong>{event.title}</strong>
                          <small>
                            {event.category} · {event.published ? 'Published' : 'Hidden'}
                          </small>
                        </div>
                        <Pencil size={17} />
                      </button>
                      <button
                        className="icon-button delete-event-button"
                        aria-label={`Delete ${event.title}`}
                        disabled={busy}
                        onClick={() => {
                          if (deleteTarget?.id === event.id) focusDeletePrompt()
                          else setDeleteTarget(event)
                        }}
                      >
                        <Trash2 size={17} />
                      </button>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}
          {tab === 'Venues' && (
            <div className="admin-columns">
              <section className="panel">
                <div className="section-heading small">
                  <h2>{editVenue ? 'Edit venue' : 'Set the scene.'}</h2>
                  {editVenue && (
                    <button className="text-button" onClick={() => setEditVenue(null)}>
                      New venue <Plus size={15} />
                    </button>
                  )}
                </div>
                <form key={editVenue?.id || 'new-venue'} onSubmit={venueSubmit}>
                  <label>
                    Venue name
                    <input name="name" required defaultValue={editVenue?.name} />
                  </label>
                  <label>
                    City
                    <input name="city" required defaultValue={editVenue?.city} />
                  </label>
                  <label>
                    Address
                    <input name="address" required defaultValue={editVenue?.address} />
                  </label>
                  {!editVenue && (
                    <label>
                      Seating rows <small>One per line: row:number of seats:section</small>
                      <textarea
                        name="rows"
                        rows={5}
                        defaultValue={'A:10:Premium\nB:10:Premium\nC:10:Standard\nD:10:Standard'}
                        required
                      />
                    </label>
                  )}
                  <button className="btn primary" disabled={busy}>
                    {editVenue ? 'Save venue' : 'Create venue & seats'}
                  </button>
                </form>
                {editVenue && (
                  <form
                    className="layout-editor"
                    onSubmit={(e) => {
                      e.preventDefault()
                      const f = new FormData(e.currentTarget)
                      void action(
                        () => api.layout(editVenue.id, rowsFrom(String(f.get('layout')))),
                        'Layout replaced.',
                      )
                    }}
                  >
                    <h3>Replace seating layout</h3>
                    <p className="fine-print">
                      Available until the venue has its first scheduled show. Existing show seats
                      are protected.
                    </p>
                    <label>
                      Rows
                      <textarea
                        name="layout"
                        required
                        rows={4}
                        defaultValue={'A:10:Standard\nB:10:Standard'}
                      />
                    </label>
                    <button className="btn secondary" disabled={busy}>
                      Replace layout
                    </button>
                  </form>
                )}
              </section>
              <section className="panel">
                <h2>Places to be.</h2>
                <div className="manage-list">
                  {venues.map((venue) => (
                    <button
                      className="manage-item"
                      key={venue.id}
                      onClick={() => setEditVenue(venue)}
                    >
                      <div>
                        <strong>{venue.name}</strong>
                        <small>
                          {venue.city} · {venue.address}
                        </small>
                      </div>
                      <MapPin size={17} />
                    </button>
                  ))}
                </div>
              </section>
            </div>
          )}
          {tab === 'Shows' && (
            <div className="admin-columns">
              <section className="panel">
                <div className="section-heading small">
                  <h2>{editShow ? 'Edit show' : 'Put a date on it.'}</h2>
                  {editShow && (
                    <button className="text-button" onClick={() => setEditShow(null)}>
                      New show <Plus size={15} />
                    </button>
                  )}
                </div>
                <form key={editShow?.id || 'new-show'} onSubmit={showSubmit}>
                  <label>
                    Event
                    <select name="event_id" required defaultValue={editShow?.event_id}>
                      <option value="">Choose an event</option>
                      {events.map((e) => (
                        <option key={e.id} value={e.id}>
                          {e.title}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Venue
                    <select name="venue_id" required defaultValue={editShow?.venue_id}>
                      <option value="">Choose a venue</option>
                      {venues.map((v) => (
                        <option key={v.id} value={v.id}>
                          {v.name} · {v.city}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Starts at (your local time)
                    <input
                      name="starts_at"
                      type="datetime-local"
                      required
                      defaultValue={editShow ? localDate(editShow.starts_at) : ''}
                    />
                  </label>
                  <label>
                    Base price (₹)
                    <input
                      name="price"
                      type="number"
                      min={0}
                      step="0.01"
                      required
                      defaultValue={editShow ? editShow.min_price / 100 : 500}
                    />
                  </label>
                  <label>
                    Section prices (optional, ₹)
                    <textarea
                      name="section_prices"
                      rows={2}
                      placeholder={'Premium:800\nStandard:500'}
                    />
                  </label>
                  <p className="fine-print">
                    Updating prices replaces all section overrides. Scheduling and prices are fixed
                    after the first reservation.
                  </p>
                  <button className="btn primary" disabled={busy}>
                    {editShow ? 'Save show' : 'Schedule show'}
                  </button>
                </form>
              </section>
              <section className="panel">
                <h2>On the calendar.</h2>
                <div className="manage-list">
                  {shows.map((show) => (
                    <div className="manage-show" key={show.id}>
                      <button className="manage-item" onClick={() => setEditShow(show)}>
                        <div>
                          <strong>{show.event_title}</strong>
                          <small>
                            {show.venue_name} · {dateTime(show.starts_at)}
                          </small>
                          <small>
                            {show.status} · {show.available_seats}/{show.total_seats} available
                          </small>
                        </div>
                        <Pencil size={17} />
                      </button>
                      {show.status === 'scheduled' && (
                        <button
                          className="text-button"
                          disabled={busy}
                          onClick={() =>
                            void action(() => api.cancelShow(show.id), 'Show cancelled.')
                          }
                        >
                          Cancel empty show
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}
          {tab === 'Generator' && <GeneratorPanel onChange={reload} />}
          {tab === 'Bookings' && (
            <section className="panel">
              <h2>Who’s coming?</h2>
              {bookings?.items.length ? (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Reference / event</th>
                        <th>Seats</th>
                        <th>Amount</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {bookings.items.map((b) => (
                        <tr key={b.id}>
                          <td>
                            <strong>{b.reference}</strong>
                            <small>
                              {b.event_title} · {dateTime(b.starts_at)}
                            </small>
                          </td>
                          <td>{seatNames(b.seats)}</td>
                          <td>
                            {money(b.total_amount)}
                            {b.refund_amount > 0 && (
                              <small>Refunded {money(b.refund_amount)}</small>
                            )}
                          </td>
                          <td>
                            <span className={`status status-${b.status}`}>{b.status}</span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <Empty title="The guest list is open">
                  Bookings will appear here as customers confirm their seats.
                </Empty>
              )}
              {bookings && bookings.total > bookings.page_size && (
                <div className="pagination">
                  <button
                    className="btn secondary"
                    disabled={bookingPage === 1}
                    onClick={() => setBookingPage(bookingPage - 1)}
                  >
                    Previous
                  </button>
                  <span>Page {bookingPage}</span>
                  <button
                    className="btn secondary"
                    disabled={bookingPage * bookings.page_size >= bookings.total}
                    onClick={() => setBookingPage(bookingPage + 1)}
                  >
                    Next
                  </button>
                </div>
              )}
            </section>
          )}
        </>
      )}
      <p className="fine-print admin-foot">
        Catalogue management shows the first 100 events and latest 100 shows.{' '}
        <Link to="/">View the customer experience →</Link>
      </p>
    </div>
  )
}
