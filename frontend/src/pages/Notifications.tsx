import { useCallback, useEffect, useState } from 'react'
import { Bell, CheckCheck } from 'lucide-react'
import { api } from '../lib/api'
import { dateTime, message } from '../lib/format'
import { useNotifications } from '../lib/notifications'
import { Empty, ErrorMessage, Loading } from '../components/ui'
import type { NotificationPage } from '../types'

export default function Notifications() {
  const [data, setData] = useState<NotificationPage | null>(null)
  const [page, setPage] = useState(1),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false)
  const { refresh } = useNotifications()
  const load = useCallback(async () => {
    setData(await api.notifications(page))
  }, [page])
  useEffect(() => {
    let alive = true
    const poll = () =>
      api
        .notifications(page)
        .then((data) => {
          if (alive) {
            setData(data)
            setError('')
          }
        })
        .catch((e) => {
          if (alive) setError(message(e))
        })
    void poll()
    const timer = setInterval(poll, 10000)
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [page])
  async function mark(id?: string) {
    setBusy(true)
    setError('')
    try {
      if (id) await api.readNotification(id)
      else await api.readAllNotifications()
      await load()
      await refresh()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="page notice-page">
      <div className="page-heading">
        <div>
          <div className="eyebrow muted">UPDATES ABOUT YOUR PLANS</div>
          <h1>Your notifications.</h1>
          <p>Cancellation and expiry notices stay here, even after an event is removed.</p>
        </div>
        <Bell size={35} className="orange" />
      </div>
      <ErrorMessage>{error}</ErrorMessage>
      {data ? (
        <>
          <div className="notice-toolbar">
            <span>
              {data.unread_count} unread · {data.total} total
            </span>
            <button
              className="btn secondary small-btn"
              disabled={busy || data.unread_count === 0}
              onClick={() => mark()}
            >
              <CheckCheck size={16} /> Mark all as read
            </button>
          </div>
          {data.items.length ? (
            <div className="inbox-list">
              {data.items.map((n) => (
                <article className={`panel inbox-notice ${n.read_at ? '' : 'unread'}`} key={n.id}>
                  <div>
                    <span className="category">
                      {n.kind === 'event_cancelled' ? 'Cancellation' : 'Expired event'}
                    </span>
                    <h2>{n.title}</h2>
                    <p>{n.message}</p>
                    <small>{dateTime(n.created_at)}</small>
                  </div>
                  {!n.read_at && (
                    <button className="text-button" disabled={busy} onClick={() => mark(n.id)}>
                      Mark as read
                    </button>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <Empty title="You’re all caught up">
              Any updates about cancelled or expired events will appear here.
            </Empty>
          )}
          {data.total > data.page_size && (
            <div className="pagination">
              <button
                className="btn secondary"
                disabled={page === 1}
                onClick={() => setPage(page - 1)}
              >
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
        </>
      ) : (
        !error && <Loading />
      )}
    </div>
  )
}
