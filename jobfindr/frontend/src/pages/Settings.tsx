import { FormEvent, useState } from 'react'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { Bar, ErrorBox, Page, Tag, fmtTime, label, msg, useApi } from '../components/ui'

const TZ = ['UTC', 'Africa/Lagos', 'Africa/Nairobi', 'Africa/Accra', 'Africa/Johannesburg', 'Europe/London', 'Europe/Berlin', 'America/New_York', 'America/Los_Angeles', 'Asia/Dubai', 'Asia/Kolkata', 'Australia/Sydney']

export function Settings() {
  const { user, setUser, logout } = useAuth(); const prefs = useApi<any>('/notifications/preferences'); const st = useApi<any>('/settings'); const sub = useApi<any>('/settings/subscription')
  const [note, setNote] = useState(''); const [err, setErr] = useState(''); const [del, setDel] = useState(false)
  const run = async (fn: () => Promise<any>, ok: string) => { setErr(''); setNote(''); try { await fn(); setNote(ok) } catch (e) { setErr(msg(e)) } }
  const saveAccount = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); const f = new FormData(e.currentTarget); run(async () => setUser(await api('/users/me', { method: 'PATCH', body: { full_name: f.get('name') } })), 'Account updated.') }
  const savePw = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); const form = e.currentTarget; const f = new FormData(form); run(async () => { await api('/users/me/password', { method: 'POST', body: { current_password: f.get('cur'), new_password: f.get('next') } }); form.reset() }, 'Password changed.') }
  const savePrefs = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); const f = new FormData(e.currentTarget); run(() => api('/settings', { method: 'PATCH', body: { timezone: f.get('tz'), currency: f.get('cur'), country: f.get('country') || null } }), 'Preferences saved.') }
  const saveNotif = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); const f = new FormData(e.currentTarget); const on = (k: string) => f.get(k) === 'on'; const qs = f.get('qs'), qe = f.get('qe')
    run(async () => { await api('/notifications/preferences', { method: 'PUT', body: { channels: { in_app: on('in_app'), email: on('email'), telegram: on('telegram') }, frequency: f.get('freq'), min_score: Number(f.get('min')), remote_only: on('remote_only'), telegram_chat_id: String(f.get('chat') || ''), ...(qs !== '' && qe !== '' ? { quiet_start: Number(qs), quiet_end: Number(qe) } : { clear_quiet_hours: true }) } }); prefs.reload() }, 'Notification settings saved.') }
  const p = prefs.data
  return (
    <Page eyebrow="SETTINGS" title="Account & preferences">
      <ErrorBox text={err} />{note && <div className="notice">{note}</div>}
      <div className="two-col">
        <form className="panel profile-form" onSubmit={saveAccount}><h3>Account</h3><label>Name<input name="name" defaultValue={user?.full_name} /></label><label>Email<input value={user?.email} disabled /></label>
          <p>{user?.email_verified ? <Tag good>Email verified</Tag> : <><Tag>Email not verified</Tag> <button type="button" className="text-link" onClick={() => run(() => api('/auth/resend-verification', { method: 'POST' }), 'Verification email sent.')}>Resend verification email</button></>}</p><button className="primary small">Save</button></form>
        <form className="panel profile-form" onSubmit={savePw}><h3>Change password</h3><label>Current password<input name="cur" type="password" required autoComplete="current-password" /></label><label>New password (10+ characters)<input name="next" type="password" minLength={10} required autoComplete="new-password" /></label><button className="primary small">Update password</button></form>
        {st.data && <form className="panel profile-form" onSubmit={savePrefs}><h3>Preferences</h3><label>Timezone<select name="tz" defaultValue={st.data.timezone}>{[...new Set([st.data.timezone, ...TZ])].map((z) => <option key={z}>{z}</option>)}</select></label><label>Currency<input name="cur" defaultValue={st.data.currency} maxLength={3} /></label><label>Country<input name="country" defaultValue={st.data.country || ''} /></label><button className="primary small">Save preferences</button></form>}
        {p && <form className="panel profile-form" onSubmit={saveNotif}><h3>Notifications</h3>
          <div className="checks"><label className="check-label"><input type="checkbox" name="in_app" defaultChecked={p.channels.in_app} /> In-app</label><label className="check-label"><input type="checkbox" name="email" defaultChecked={p.channels.email} /> Email</label><label className="check-label"><input type="checkbox" name="telegram" defaultChecked={p.channels.telegram} /> Telegram (needs a plan that includes it)</label></div>
          <div className="grid2"><label>How often<select name="freq" defaultValue={p.frequency}><option value="instant">Instantly</option><option value="daily">Daily digest (08:00)</option><option value="weekly">Weekly digest (Monday 08:00)</option></select></label><label>Only matches of at least (%)<input name="min" type="number" min={0} max={100} defaultValue={p.min_score} /></label>
            <label>Quiet from (hour, 0–23)<input name="qs" type="number" min={0} max={23} defaultValue={p.quiet_start ?? ''} /></label><label>Quiet until (hour)<input name="qe" type="number" min={0} max={23} defaultValue={p.quiet_end ?? ''} /></label>
            <label>Telegram chat ID<input name="chat" defaultValue={p.telegram_chat_id} /></label></div>
          <label className="check-label"><input type="checkbox" name="remote_only" defaultChecked={p.remote_only} /> Remote jobs only</label><button className="primary small">Save notification settings</button></form>}
      </div>
      {sub.data && <div className="panel"><h3>Plan &amp; usage</h3><p>You are on the <b>{sub.data.plan.name}</b> plan. Limits are configurable; billing is not connected yet.</p>
        <div className="grid3">{Object.entries(sub.data.usage).map(([k, v]: any) => <Bar key={k} label={`${label(k)} (${v.used}/${v.limit})`} value={Math.min(1, v.used / v.limit)} />)}</div><small className="muted">Monthly counters reset each month ({sub.data.period}).</small></div>}
      <div className="panel"><h3>Privacy &amp; data</h3><p>Your CVs and profile are private to your account. Deleting your account permanently removes your profile, CVs, sources, applications and notifications.</p>
        {!del ? <button className="secondary small" onClick={() => setDel(true)}>Delete my account…</button> :
          <form className="inline-add wrap" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); run(async () => { await api('/users/me', { method: 'DELETE', body: { password: f.get('pw') } }); await logout() }, 'Account deleted.') }}><input name="pw" type="password" placeholder="Confirm with your password" required aria-label="Password" /><button className="primary small">Delete permanently</button><button type="button" className="secondary small" onClick={() => setDel(false)}>Cancel</button></form>}
        <p><button className="text-link" onClick={() => logout()}>Sign out</button></p></div>
    </Page>
  )
}

export function Notifications() {
  const { data, error, reload } = useApi<any[]>('/notifications?limit=50')
  return (
    <Page eyebrow="NOTIFICATIONS" title="Updates" actions={<button className="secondary small" onClick={async () => { await api('/notifications/read-all', { method: 'POST' }); reload() }}>Mark all read</button>}>
      <ErrorBox text={error} />{data?.length === 0 && <div className="empty-state"><h3>All quiet</h3><p>New strong matches, approvals and source problems will appear here.</p></div>}
      {data?.map((n) => <div key={n.id} className={'line panel tight' + (n.read ? ' read' : '')}><div className="row-between"><b>{n.title}</b><span className="muted">{fmtTime(n.created_at)}</span></div><p>{n.body}</p>{!n.read && <button className="text-link" onClick={async () => { await api(`/notifications/${n.id}/read`, { method: 'POST' }); reload() }}>Mark read</button>}</div>)}
    </Page>
  )
}
