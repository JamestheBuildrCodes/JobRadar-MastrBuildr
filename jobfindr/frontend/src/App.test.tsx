import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import App from './App'
import { setSession } from './lib/api'

afterEach(() => { vi.restoreAllMocks(); setSession(null); window.location.hash = '' })

it('shows the sign-in screen when there is no session', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 401 }))
  render(<App />)
  await waitFor(() => expect(screen.getByText('Welcome back')).toBeTruthy())
  expect(screen.getByLabelText('Email')).toBeTruthy()
})

it('shows all nine sections once signed in', async () => {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = String(input); const ok = (b: unknown) => new Response(JSON.stringify(b), { status: 200 })
    if (url.endsWith('/auth/refresh')) return ok({ access_token: 't' })
    if (url.endsWith('/users/me')) return ok({ id: '1', email: 'a@b.co', full_name: 'Ada L', email_verified: true })
    if (url.includes('/analytics/overview')) return ok({ kpis: { jobs_discovered: 0, new_today: 0, relevant_matches: 0, high_priority: 0, applications_in_progress: 0, applications_submitted: 0, interviews: 0, saved: 0, offers: 0 },
      rates: { response_rate: { available: false, value: null }, interview_rate: { available: false }, offer_rate: { available: false } }, jobs_over_time: [], source_health: [], upcoming: [], recent_activity: [], match_distribution: {}, applications_by_status: {} })
    if (url.includes('/matches')) return ok({ items: [], total: 0 })
    if (url.includes('/unread-count')) return ok({ count: 0 })
    return ok([])
  })
  render(<App />)
  await waitFor(() => expect(screen.getByText('Welcome, Ada')).toBeTruthy())
  for (const name of ['Overview', 'Discover Jobs', 'My Matches', 'Sources', 'Career Profile', 'Applications', 'Automation', 'Analytics', 'Settings']) expect(screen.getByRole('link', { name })).toBeTruthy()
  expect(screen.getByText(/Let’s get you set up/)).toBeTruthy()   // first-run empty state, no invented numbers
})
