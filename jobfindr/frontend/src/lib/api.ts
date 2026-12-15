// Thin API client: access token lives in memory only; the refresh token is an httpOnly cookie the browser sends to /api/auth.
export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) { super(message) }
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')

let access: string | null = null
let refreshing: Promise<boolean> | null = null
let onExpired: () => void = () => {}

export const setSession = (token: string | null) => { access = token }
export const hasSession = () => access !== null
export const setOnExpired = (fn: () => void) => { onExpired = fn }

export function refreshSession(): Promise<boolean> {
  if (!refreshing) {
    refreshing = fetch(`${API_BASE_URL}/api/auth/refresh`, { method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: '{}' })
      .then(async (r) => {
        if (!r.ok) { access = null; return false }
        access = (await r.json()).access_token
        return true
      })
      .catch(() => { access = null; return false })
      .finally(() => { refreshing = null })
  }
  return refreshing
}

type Opts = { method?: string; body?: unknown; form?: FormData }

function send(path: string, o: Opts) {
  const headers: Record<string, string> = {}
  if (access) headers.Authorization = `Bearer ${access}`
  let body: BodyInit | undefined
  if (o.form) body = o.form
  else if (o.body !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(o.body) }
  return fetch(`${API_BASE_URL}/api${path}`, { method: o.method || 'GET', headers, body, credentials: 'include' })
}

export async function api<T = any>(path: string, o: Opts = {}): Promise<T> {
  let r = await send(path, o)
  if (r.status === 401 && access && !path.startsWith('/auth/')) {
    if (await refreshSession()) r = await send(path, o)
    else { onExpired(); throw new ApiError(401, 'session_expired', 'Your session has ended. Please sign in again.') }
  }
  if (r.status === 204) return undefined as T
  const text = await r.text()
  let data: any = null
  try { data = text ? JSON.parse(text) : null } catch { /* non-JSON error page */ }
  if (!r.ok) {
    const e = data?.error
    throw new ApiError(r.status, e?.code || 'error', e?.message || `Request failed (${r.status})`, e?.details)
  }
  return data as T
}

export async function download(path: string, filename: string) {
  const r = await send(path, {})
  if (!r.ok) throw new ApiError(r.status, 'download_failed', 'Could not download the file.')
  const url = URL.createObjectURL(await r.blob())
  const a = document.createElement('a'); a.href = url; a.download = filename; a.click(); URL.revokeObjectURL(url)
}
