import { useState, type FormEvent } from 'react'
import { ArrowRight, Ticket } from 'lucide-react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { message, safeNext } from '../lib/format'
import { ErrorMessage } from '../components/ui'

export default function Auth({ register = false }: { register?: boolean }) {
  const { setUser } = useAuth()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setBusy(true)
    setError('')
    const data = new FormData(e.currentTarget)
    try {
      const account = register
        ? await api.register(
            String(data.get('name')),
            String(data.get('email')),
            String(data.get('password')),
          )
        : await api.login(String(data.get('email')), String(data.get('password')))
      setUser(account)
      navigate(safeNext(params.get('next')), { replace: true })
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="auth-layout">
      <div className="auth-art">
        <Ticket size={40} />
        <h1>
          Great plans.
          <br />
          Your people.
          <br />
          <i>Good memories.</i>
        </h1>
        <p>Your next story starts with a ticket.</p>
        <span>✳</span>
      </div>
      <div className="auth-form">
        <div className="eyebrow muted">YOU’RE IN GOOD COMPANY</div>
        <h1>{register ? 'Make yourself at home.' : 'Good to see you again.'}</h1>
        <p>{register ? 'A few details, then we’re off.' : 'Your next good night is waiting.'}</p>
        <ErrorMessage>{error}</ErrorMessage>
        <form onSubmit={submit}>
          {register && (
            <label>
              Your name
              <input
                name="name"
                autoComplete="name"
                required
                maxLength={80}
                placeholder="What should we call you?"
              />
            </label>
          )}
          <label>
            Email address
            <input
              name="email"
              type="email"
              autoComplete="email"
              required
              placeholder="you@example.com"
            />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete={register ? 'new-password' : 'current-password'}
              required
              minLength={register ? 10 : 1}
              maxLength={128}
              placeholder={register ? 'At least 10 characters' : 'Your password'}
            />
          </label>
          <button className="btn primary full" disabled={busy}>
            {busy ? 'One moment…' : register ? 'Create account' : 'Sign in'}
            <ArrowRight size={18} />
          </button>
        </form>
        <p className="auth-switch">
          {register ? 'Already part of the crowd?' : 'First time here?'}{' '}
          <Link to={`${register ? '/login' : '/register'}?${params}`}>
            {register ? 'Sign in' : 'Create an account'}
          </Link>
        </p>
      </div>
    </div>
  )
}
