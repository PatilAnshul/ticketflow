import { useEffect, useState, type FormEvent } from 'react'
import { CalendarClock, Shuffle } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { dateTime, message } from '../lib/format'
import { ErrorMessage, Loading, Success } from './ui'
import type { GeneratorSettings } from '../types'

export default function GeneratorPanel({ onChange }: { onChange: () => Promise<void> }) {
  const [settings, setSettings] = useState<GeneratorSettings | null>(null)
  const [error, setError] = useState(''),
    [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false),
    [lastEvent, setLastEvent] = useState('')
  useEffect(() => {
    let alive = true
    const refresh = () =>
      api
        .generator()
        .then((data) => {
          if (alive) setSettings(data)
        })
        .catch((e) => {
          if (alive) setError(message(e))
        })
    void refresh()
    const timer = setInterval(refresh, 15000)
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [])
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const settings = await api.saveGenerator({
        enabled: data.get('enabled') === 'on',
        interval_seconds: Math.round(Number(data.get('interval')) * 60),
        lead_minutes: Number(data.get('lead')),
        max_upcoming: Number(data.get('capacity')),
      })
      setSettings(settings)
      setSuccess(
        settings.enabled
          ? 'Automatic additions are on. The next maintenance pass will add an event.'
          : 'Automatic additions are paused. Existing events will still expire on time.',
      )
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  async function generate() {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const event = await api.generateEvent()
      setLastEvent(event.event_id)
      setSettings(await api.generator())
      await onChange()
      setSuccess('A new event, show and seating layout are ready.')
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  if (!settings) return error ? <ErrorMessage>{error}</ErrorMessage> : <Loading />
  return (
    <div className="generator-area">
      <ErrorMessage>{error}</ErrorMessage>
      {success && (
        <Success>
          {success}
          {lastEvent && <Link to={`/events/${lastEvent}`}>View the event →</Link>}
        </Success>
      )}
      <div className="admin-columns">
        <section className="panel">
          <div className="section-heading small">
            <h2>Keep the plans coming.</h2>
            <Shuffle size={23} />
          </div>
          <p className="generator-intro">
            Add a random pop-up event with its own venue, show, seats and prices. No external
            service needed.
          </p>
          <button className="btn primary" disabled={busy} onClick={generate}>
            <Shuffle size={17} />
            {busy ? 'Working…' : 'Generate random event'}
          </button>
          <div className="policy">
            <CalendarClock size={22} />
            <div>
              <strong>Fresh plans, with an end date.</strong>
              <p>
                Each generated listing expires when its show ends. It leaves discovery
                automatically; bookings and payment history stay available.
              </p>
            </div>
          </div>
          <div className="generator-facts">
            <div className="summary-line">
              <span>Automatic additions</span>
              <strong>{settings.enabled ? 'Running' : 'Paused'}</strong>
            </div>
            <div className="summary-line">
              <span>Events generated</span>
              <strong>{settings.generated_count}</strong>
            </div>
            <div className="summary-line">
              <span>Next scheduled run</span>
              <strong>
                {settings.enabled && settings.next_run_at
                  ? dateTime(settings.next_run_at)
                  : 'Paused'}
              </strong>
            </div>
            <div className="summary-line">
              <span>Last event added</span>
              <strong>{settings.last_run_at ? dateTime(settings.last_run_at) : 'None yet'}</strong>
            </div>
          </div>
        </section>
        <section className="panel">
          <h2>Set the rhythm.</h2>
          <form onSubmit={save} key={String(settings.enabled)}>
            <label className="radio-label">
              <input type="checkbox" name="enabled" defaultChecked={settings.enabled} /> Add events
              automatically
            </label>
            <label>
              Add an event every (minutes)
              <input
                name="interval"
                type="number"
                min={0.5}
                max={1440}
                step={0.5}
                defaultValue={settings.interval_seconds / 60}
                required
              />
            </label>
            <label>
              Shows start at least this far ahead (minutes)
              <input
                name="lead"
                type="number"
                min={1}
                max={10080}
                defaultValue={settings.lead_minutes}
                required
              />
            </label>
            <label>
              Maximum live generated events
              <input
                name="capacity"
                type="number"
                min={1}
                max={50}
                defaultValue={settings.max_upcoming}
                required
              />
            </label>
            <button className="btn dark" disabled={busy}>
              {busy ? 'Saving…' : 'Save schedule'}
            </button>
          </form>
          <p className="fine-print">
            The local maintenance process checks every 10 seconds. A paused or stopped app catches
            up with one event when it restarts. At the live-event limit it waits for room. The
            discovery page refreshes every 15 seconds.
          </p>
        </section>
      </div>
    </div>
  )
}
