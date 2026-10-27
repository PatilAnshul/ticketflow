import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { api } from './api'
import { useAuth } from './auth'
import type { Notification, NotificationPage } from '../types'

interface Notices {
  unread: number
  latest: Notification | null
  refresh: () => Promise<void>
  dismiss: () => void
}
const NoticesContext = createContext<Notices | null>(null)
export function NotificationsProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const accountId = user?.id
  const currentAccount = useRef(accountId)
  currentAccount.current = accountId
  const announced = useRef(new Set<string>())
  const [unread, setUnread] = useState(0)
  const [latest, setLatest] = useState<Notification | null>(null)

  const apply = useCallback((data: NotificationPage, requestedAccount: string) => {
    if (currentAccount.current !== requestedAccount) return
    setUnread(data.unread_count)
    const notice = data.items[0]
    if (!notice || notice.read_at) {
      setLatest(null)
      return
    }
    if (!announced.current.has(notice.id)) {
      announced.current.add(notice.id)
      setLatest(notice)
    } else {
      setLatest((current) => (current?.id === notice.id ? current : null))
    }
  }, [])

  const refresh = useCallback(async () => {
    if (!accountId) return
    apply(await api.notifications(1, 1, true), accountId)
  }, [accountId, apply])
  const dismiss = useCallback(() => setLatest(null), [])

  useEffect(() => {
    let alive = true
    setUnread(0)
    setLatest(null)
    announced.current.clear()
    if (!accountId) return
    const poll = () =>
      api
        .notifications(1, 1, true)
        .then((data) => {
          if (alive) apply(data, accountId)
        })
        .catch(() => {})
    void poll()
    const timer = setInterval(poll, 10000)
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [accountId, apply])
  return (
    <NoticesContext.Provider value={{ unread, latest, refresh, dismiss }}>
      {children}
    </NoticesContext.Provider>
  )
}
export function useNotifications() {
  const value = useContext(NoticesContext)
  if (!value) throw new Error('Missing NotificationsProvider')
  return value
}
