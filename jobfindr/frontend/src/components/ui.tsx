import { Component, ErrorInfo, ReactNode, useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../lib/api'

export function useApi<T = any>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string>('')
  const [loading, setLoading] = useState(!!path)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!path) return
    let live = true
    setLoading(true)
    api<T>(path).then((d) => { if (live) { setData(d); setError('') } }).catch((e: ApiError) => { if (live) setError(e.message) }).finally(() => { if (live) setLoading(false) })
    return () => { live = false }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, tick, ...deps])
  return { data, error, loading, reload: useCallback(() => setTick((t) => t + 1), []), setData }
}

export const msg = (e: unknown) => (e instanceof ApiError ? e.message : 'Something went wrong. Please try again.')

export function Page({ eyebrow, title, intro, actions, children }: { eyebrow?: string; title: string; intro?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <>
      <div className="page-heading"><div><span className="eyebrow">{eyebrow}</span><h1>{title}</h1>{intro && <p>{intro}</p>}</div><div className="row-actions">{actions}</div></div>
      {children}
    </>
  )
}
export const Loading = () => <div className="loading-line" role="status" aria-label="Loading" />
export const ErrorBox = ({ text }: { text?: string }) => (text ? <div className="error" role="alert">{text}</div> : null)
export const Empty = ({ title, body, to, cta }: { title: string; body: string; to?: string; cta?: string }) => (
  <div className="empty-state"><h3>{title}</h3><p>{body}</p>{to && <Link className="primary small" to={to}>{cta}</Link>}</div>
)
export const Stat = ({ label, value, note }: { label: string; value: ReactNode; note?: string }) => (
  <div className="stat-card"><span>{label}</span><strong>{value}</strong>{note && <small>{note}</small>}</div>
)
export const Field = ({ label, children }: { label: string; children: ReactNode }) => <label>{label}{children}</label>
export const Tag = ({ children, good }: { children: ReactNode; good?: boolean }) => <span className={'pill' + (good ? ' good' : '')}>{children}</span>
export const Bar = ({ label, value, note }: { label: string; value: number | null; note?: string }) => (
  <div className="bar-row"><div><span>{label}</span><em>{value === null ? 'unknown' : Math.round(value * 100) + '%'}</em></div><div className="bar"><i style={{ width: `${(value ?? 0) * 100}%` }} className={value === null ? 'unk' : ''} /></div>{note && <small>{note}</small>}</div>
)

export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  useEffect(() => {
    if (!open) return
    const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', h); return () => window.removeEventListener('keydown', h)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="drawer-back" onClick={onClose}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head"><h3>{title}</h3><button className="icon-button" onClick={onClose} aria-label="Close">✕</button></div>
        {children}
      </aside>
    </div>
  )
}

export const fmtDate = (s?: string | null) => (s ? new Date(s).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '—')
export const fmtTime = (s?: string | null) => (s ? new Date(s).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—')
export const label = (s: string) => s.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
export const salary = (j: any) => (j.salary_min ? `${j.salary_currency || ''} ${j.salary_min.toLocaleString()}${j.salary_max && j.salary_max !== j.salary_min ? '–' + j.salary_max.toLocaleString() : ''}${j.salary_period ? ' / ' + j.salary_period : ''}`.trim() : '')
export const scoreClass = (c: string) => (c === 'excellent' || c === 'strong' ? ' good' : '')


type BoundaryState = { failed: boolean }
export class AppErrorBoundary extends Component<{ children: ReactNode }, BoundaryState> {
  state: BoundaryState = { failed: false }
  static getDerivedStateFromError(): BoundaryState { return { failed: true } }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error('Job Findr UI error', error, info.componentStack) }
  render() {
    if (this.state.failed) return <main className="content"><div className="empty-state"><h2>Something went wrong</h2><p>This page hit an unexpected error. Your saved account data has not been deleted.</p><button className="primary" onClick={() => this.setState({ failed: false })}>Try again</button></div></main>
    return this.props.children
  }
}
