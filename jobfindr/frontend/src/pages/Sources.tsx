import { FormEvent, useState } from 'react'
import { api } from '../lib/api'
import { Empty, ErrorBox, Loading, Page, Tag, fmtTime, label, msg, useApi } from '../components/ui'

const HELP: Record<string, string> = {
  rss: 'Paste a job feed URL (RSS or Atom). You can validate it first.',
  website: 'A public careers page. Job Findr reads schema.org job data, respects robots.txt and never logs in or bypasses blocks.',
  ats: 'A public Greenhouse or Lever job board. Enter the board token (the company slug in its job-board URL).',
  telegram: 'A public channel handle such as @remote_jobs. Needs Telegram API credentials configured on the server.',
}

export function Sources() {
  const { data, error, loading, reload } = useApi<any[]>('/sources')
  const [kind, setKind] = useState('rss'); const [err, setErr] = useState(''); const [info, setInfo] = useState(''); const [show, setShow] = useState(false)
  const [runs, setRuns] = useState<Record<string, any[]>>({}); const [confirm, setConfirm] = useState<string | null>(null)
  const guard = async (fn: () => Promise<any>, ok = '') => { setErr(''); try { await fn(); if (ok) setInfo(ok); reload() } catch (e) { setErr(msg(e)) } }
  const add = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const f = new FormData(e.currentTarget)
    const config: any = {}; if (kind === 'ats') config.provider = f.get('provider'); if (kind === 'website' && f.get('selector')) config.link_selector = f.get('selector')
    guard(async () => { await api('/sources', { method: 'POST', body: { kind, name: f.get('name'), location: f.get('location'), scan_interval_minutes: Number(f.get('interval') || 60), config } }); setShow(false) }, 'Source added. Scan it now or wait for the schedule.')
  }
  const validate = async (e: React.MouseEvent<HTMLButtonElement>) => {
    const form = (e.currentTarget.closest('form') as HTMLFormElement); const url = String(new FormData(form).get('location') || '')
    try { const r = await api('/sources/validate', { method: 'POST', body: { url } }); setInfo(r.valid ? (r.type === 'feed' ? `Valid feed with ${r.entries} entries. Example: ${r.sample[0] || '—'}` : `Found feeds: ${r.feeds.join(', ')}`) : 'No feed found at that address.') } catch (x) { setErr(msg(x)) }
  }
  const showRuns = async (id: string) => setRuns({ ...runs, [id]: runs[id] ? (undefined as any) : await api(`/sources/${id}/runs`) })
  return (
    <Page eyebrow="SOURCES" title="Where Job Findr looks" intro="Connect the places you already follow. A failing source never stops the others." actions={<button className="primary small" onClick={() => setShow(!show)}>{show ? 'Close' : 'Add a source'}</button>}>
      <ErrorBox text={err || error} />{info && <div className="notice">{info}</div>}
      {show && (
        <form className="panel profile-form" onSubmit={add}>
          <div className="grid3">
            <label>Type<select value={kind} onChange={(e) => setKind(e.target.value)}><option value="rss">RSS / Atom feed</option><option value="website">Careers website</option><option value="ats">Greenhouse / Lever board</option><option value="telegram">Telegram channel</option></select></label>
            <label>Name<input name="name" required minLength={2} placeholder="e.g. Remote jobs feed" /></label>
            <label>{kind === 'ats' ? 'Board token' : kind === 'telegram' ? 'Channel handle' : 'URL'}<input name="location" required placeholder={kind === 'telegram' ? '@channel_name' : kind === 'ats' ? 'acme' : 'https://…'} /></label>
            {kind === 'ats' && <label>Provider<select name="provider"><option value="greenhouse">Greenhouse</option><option value="lever">Lever</option></select></label>}
            {kind === 'website' && <label>Job link selector (optional)<input name="selector" placeholder="a.job-link" /></label>}
            <label>Scan every (minutes)<input name="interval" type="number" min={15} defaultValue={60} /></label>
          </div>
          <small className="muted">{HELP[kind]}</small>
          <div className="row-actions">{kind === 'rss' && <button type="button" className="secondary small" onClick={validate}>Validate feed</button>}<button className="primary small">Save source</button></div>
        </form>
      )}
      {loading && <Loading />}
      {data?.length === 0 && <Empty title="No sources yet" body="Add an RSS feed or a public careers page. Job Findr will scan it on a schedule, extract jobs and remove duplicates." />}
      {data?.map((s) => (
        <div key={s.id} className="col-block">
          <div className="source-row">
            <Tag>{s.kind}</Tag>
            <div className="source-info"><b>{s.name}</b><div className="muted">{s.location}</div>
              <div className="muted">Last success {fmtTime(s.last_success_at)} · next scan {s.status === 'active' ? fmtTime(s.next_scan_at) : '—'} · every {s.scan_interval_minutes} min · {s.jobs_found} jobs</div>
              {s.last_error && <div className="warn">⚠ {s.last_error}</div>}
              {s.kind === 'telegram' && !s.ingestion_available && <div className="warn">Telegram ingestion is not configured on this server.</div>}</div>
            <Tag good={s.status === 'active'}>{s.status}</Tag>
            <div className="row-actions">
              <button className="secondary small" disabled={s.status === 'paused'} onClick={() => guard(() => api(`/sources/${s.id}/scan`, { method: 'POST' }), 'Scan queued. Results appear in Discover shortly.')}>Scan now</button>
              <button className="secondary small" onClick={() => guard(() => api(`/sources/${s.id}/${s.status === 'active' ? 'pause' : 'resume'}`, { method: 'POST' }))}>{s.status === 'active' ? 'Pause' : 'Resume'}</button>
              <button className="secondary small" onClick={() => showRuns(s.id)}>History</button>
              {confirm === s.id ? <><button className="primary small" onClick={() => { setConfirm(null); guard(() => api(`/sources/${s.id}`, { method: 'DELETE' })) }}>Confirm remove</button><button className="secondary small" onClick={() => setConfirm(null)}>Cancel</button></> : <button className="secondary small" onClick={() => setConfirm(s.id)}>Remove</button>}
            </div>
          </div>
          {runs[s.id] && <div className="panel tight">{runs[s.id].length === 0 ? <small>No scans yet.</small> : runs[s.id].map((r) => <div key={r.id} className="muted">{fmtTime(r.started_at)} · {label(r.status)} · {r.items_seen} items · {r.jobs_created} new jobs{r.error ? ` · ${r.error}` : ''}</div>)}</div>}
        </div>
      ))}
    </Page>
  )
}
