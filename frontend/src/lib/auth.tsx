import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, ApiError, setCsrf } from './api'
import type { Account } from '../types'

interface Auth {
  user: Account | null
  loading: boolean
  error: string
  setUser: (user: Account | null) => void
  logout: () => Promise<void>
}
const AuthContext = createContext<Auth | null>(null)
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, updateUser] = useState<Account | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  function setUser(account: Account | null) {
    setCsrf(account?.csrf_token || '')
    updateUser(account)
  }
  useEffect(() => {
    let alive = true
    api
      .me()
      .then((account) => {
        if (alive) setUser(account)
      })
      .catch((error) => {
        if (alive && !(error instanceof ApiError && error.status === 401))
          setError('The server is unavailable. Please refresh in a moment.')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [])
  async function logout() {
    await api.logout()
    setUser(null)
  }
  return (
    <AuthContext.Provider value={{ user, loading, error, setUser, logout }}>
      {children}
    </AuthContext.Provider>
  )
}
export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error('Missing AuthProvider')
  return value
}
