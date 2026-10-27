import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api } from './api'
import { useAuth } from './auth'

interface Notices {
  unread: number
  refresh: () => Promise<void>
}
const NoticesContext = createContext<Notices | null>(null)
export function NotificationsProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const [unread, setUnread] = useState(0)
  const refresh = useCallback(async () => {
    if (!user) {
      setUnread(0)
      return
    }
    const data = await api.notifications(1, 1)
    setUnread(data.unread_count)
  }, [user?.id])
  useEffect(() => {
    let alive = true
    setUnread(0)
    if (!user) return
    const poll = () =>
      api
        .notifications(1, 1)
        .then((data) => {
          if (alive) setUnread(data.unread_count)
        })
        .catch(() => {})
    void poll()
    const timer = setInterval(poll, 10000)
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [user?.id])
  return <NoticesContext.Provider value={{ unread, refresh }}>{children}</NoticesContext.Provider>
}
export function useNotifications() {
  const value = useContext(NoticesContext)
  if (!value) throw new Error('Missing NotificationsProvider')
  return value
}
