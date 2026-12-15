import { FormEvent, useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { ErrorBox, msg } from '../components/ui'

function Shell({ title, sub, children }: { title: string; sub: string; children: React.ReactNode }) {
  return (
    <div className="auth-shell">
      <div className="auth-visual">
        <a className="brand" href="/"><span className="brand-mark" />job findr</a>
        <div><span className="eyebrow lime">YOUR NEXT MOVE</span><h2>Your next move deserves more than another tab.</h2>
          <p>One career profile. Every job source. Matches you can explain. Applications that always wait for your approval.</p></div>
      </div>
      <div className="auth-card"><span className="eyebrow">JOB FINDR</span><h2>{title}</h2><p>{sub}</p>{children}</div>
    </div>
  )
}

export function Login() {
  const { user, login } = useAuth(); const nav = useNavigate()
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)
  if (user) return <Navigate to="/" replace />
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const f = new FormData(e.currentTarget); setBusy(true); setErr('')
    try { await login(String(f.get('email')), String(f.get('password'))); nav('/') } catch (x) { setErr(msg(x)) } finally { setBusy(false) }
  }
  return (
    <Shell title="Welcome back" sub="Sign in to your workspace.">
      <form onSubmit={submit}><ErrorBox text={err} />
        <label>Email<input name="email" type="email" autoComplete="email" required /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
        <button className="primary wide" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <p className="switch"><Link to="/forgot">Forgot your password?</Link></p>
        <p className="switch">New here? <Link to="/register">Create an account</Link></p>
      </form>
    </Shell>
  )
}

export function Register() {
  const { user, register } = useAuth(); const nav = useNavigate()
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)
  if (user) return <Navigate to="/" replace />
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const f = new FormData(e.currentTarget); setBusy(true); setErr('')
    try { await register(String(f.get('email')), String(f.get('password')), String(f.get('name'))); nav('/profile') } catch (x) { setErr(msg(x)) } finally { setBusy(false) }
  }
  return (
    <Shell title="Create your workspace" sub="Start with your profile, then connect the sources you already follow.">
      <form onSubmit={submit}><ErrorBox text={err} />
        <label>Full name<input name="name" autoComplete="name" required /></label>
        <label>Email<input name="email" type="email" autoComplete="email" required /></label>
        <label>Password (10+ characters)<input name="password" type="password" minLength={10} autoComplete="new-password" required /></label>
        <button className="primary wide" disabled={busy}>{busy ? 'Creating…' : 'Create account'}</button>
        <p className="switch">Already have an account? <Link to="/login">Sign in</Link></p>
        <small>Job Findr never submits an application for you. You review and approve everything.</small>
      </form>
    </Shell>
  )
}

export function Forgot() {
  const [done, setDone] = useState(false); const [err, setErr] = useState('')
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const f = new FormData(e.currentTarget)
    try { await api('/auth/request-password-reset', { method: 'POST', body: { email: String(f.get('email')) } }); setDone(true) } catch (x) { setErr(msg(x)) }
  }
  return (
    <Shell title="Reset your password" sub="We will email you a link if the address has an account.">
      {done ? <p>If an account exists for that email, a reset link is on its way.</p> :
        <form onSubmit={submit}><ErrorBox text={err} /><label>Email<input name="email" type="email" required /></label><button className="primary wide">Send reset link</button></form>}
      <p className="switch"><Link to="/login">Back to sign in</Link></p>
    </Shell>
  )
}

export function ResetPassword() {
  const [q] = useSearchParams(); const [ok, setOk] = useState(false); const [err, setErr] = useState('')
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const f = new FormData(e.currentTarget)
    try { await api('/auth/reset-password', { method: 'POST', body: { token: q.get('token') || '', new_password: String(f.get('password')) } }); setOk(true) } catch (x) { setErr(msg(x)) }
  }
  return (
    <Shell title="Choose a new password" sub="Signing in again is required on every device after a reset.">
      {ok ? <p>Password updated. <Link to="/login">Sign in</Link></p> :
        <form onSubmit={submit}><ErrorBox text={err} /><label>New password (10+ characters)<input name="password" type="password" minLength={10} required /></label><button className="primary wide">Update password</button></form>}
    </Shell>
  )
}

export function VerifyEmail() {
  const [q] = useSearchParams(); const [state, setState] = useState<'idle' | 'ok' | 'bad'>('idle')
  useEffect(() => {
    let active = true
    api('/auth/verify-email', { method: 'POST', body: { token: q.get('token') || '' } })
      .then(() => { if (active) setState('ok') })
      .catch(() => { if (active) setState('bad') })
    return () => { active = false }
  }, [q])
  return <Shell title="Email verification" sub="">{state === 'idle' ? <p>Checking…</p> : state === 'ok' ? <p>Your email is verified. <Link to="/">Open your workspace</Link></p> : <p className="error">This link is invalid or has expired. Request a new one from Settings.</p>}</Shell>
}
