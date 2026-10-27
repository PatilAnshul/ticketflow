import { useState, type FormEvent } from 'react'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { message } from '../lib/format'
import { ErrorMessage, Success } from '../components/ui'

export default function Profile() {
  const { user, setUser } = useAuth()
  const [error, setError] = useState(''),
    [saved, setSaved] = useState(false),
    [busy, setBusy] = useState(false)
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setBusy(true)
    setSaved(false)
    setError('')
    const data = new FormData(e.currentTarget)
    try {
      setUser(await api.profile(String(data.get('name'))))
      setSaved(true)
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="page profile-page">
      <div className="eyebrow muted">THE PERSON BEHIND THE PLANS</div>
      <h1>Your account.</h1>
      <ErrorMessage>{error}</ErrorMessage>
      {saved && <Success>Details updated.</Success>}
      <form className="panel" onSubmit={save}>
        <label>
          Your name
          <input name="name" defaultValue={user?.name} required maxLength={80} />
        </label>
        <label>
          Email address
          <input value={user?.email || ''} disabled />
        </label>
        <p className="fine-print">Account type: {user?.role}</p>
        <button className="btn primary" disabled={busy}>
          {busy ? 'Saving…' : 'Save changes'}
        </button>
      </form>
    </div>
  )
}
