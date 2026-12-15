import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api, setSession, setOnExpired } from './api'

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

describe('api client', () => {
  beforeEach(() => { setSession('old-token') })
  afterEach(() => { vi.restoreAllMocks(); setSession(null) })

  it('sends the bearer token and parses JSON', async () => {
    const f = vi.spyOn(globalThis, 'fetch').mockResolvedValue(json(200, { ok: 1 }))
    expect(await api('/jobs')).toEqual({ ok: 1 })
    expect((f.mock.calls[0][1] as RequestInit).headers).toMatchObject({ Authorization: 'Bearer old-token' })
  })

  it('refreshes once on 401 and retries with the new token', async () => {
    const f = vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(json(401, { error: { code: 'invalid_token', message: 'x' } }))
      .mockResolvedValueOnce(json(200, { access_token: 'new-token' }))
      .mockResolvedValueOnce(json(200, { items: [] }))
    expect(await api('/jobs')).toEqual({ items: [] })
    expect(f.mock.calls[1][0]).toBe('/api/auth/refresh')
    expect((f.mock.calls[2][1] as RequestInit).headers).toMatchObject({ Authorization: 'Bearer new-token' })
  })

  it('signs the user out when refresh fails', async () => {
    const expired = vi.fn(); setOnExpired(expired)
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(json(401, {})).mockResolvedValueOnce(json(401, {}))
    await expect(api('/jobs')).rejects.toMatchObject({ code: 'session_expired' })
    expect(expired).toHaveBeenCalled()
  })

  it('does not try to refresh failed logins and surfaces the server message', async () => {
    const f = vi.spyOn(globalThis, 'fetch').mockResolvedValue(json(401, { error: { code: 'invalid_credentials', message: 'Incorrect email or password.' } }))
    await expect(api('/auth/login', { method: 'POST', body: {} })).rejects.toBeInstanceOf(ApiError)
    expect(f).toHaveBeenCalledTimes(1)
  })

  it('handles 204 responses', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(null, { status: 204 }))
    expect(await api('/jobs/1/save', { method: 'DELETE' })).toBeUndefined()
  })
})
