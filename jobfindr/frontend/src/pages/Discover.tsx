import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Search } from 'lucide-react'
import { api } from '../lib/api'
import { Bar, Drawer, Empty, ErrorBox, Loading, Page, Tag, fmtDate, label, msg, salary, scoreClass } from '../components/ui'

export function JobCard({ j, onOpen, onChange }: { j: any; onOpen: () => void; onChange: () => void }) {
  const act = async (kind: 'save' | 'dismiss') => {
    if (kind === 'save') await (j.saved ? api(`/jobs/${j.id}/save`, { method: 'DELETE' }) : api(`/jobs/${j.id}/save`, { method: 'POST', body: {} }))
    else await api(`/jobs/${j.id}/dismiss`, { method: 'POST', body: {} })
    onChange()
  }
  return (
    <article className="job-card">
      <div className="job-main">
        <h3 className="link" onClick={onOpen} role="button" tabIndex={0} onKeyDown={(e) => e.key === 'Enter' && onOpen()}>{j.title}</h3>
        <div className="job-meta">{[j.company, j.location, j.work_mode && label(j.work_mode), j.employment_type && label(j.employment_type), salary(j)].filter(Boolean).join(' · ')}</div>
        <div className="chips">{j.category !== 'other' && <Tag>{label(j.category)}</Tag>}{j.sources?.map((s: any) => <Tag key={s.id}>{s.name}</Tag>)}</div>
        <small className="muted">Found {fmtDate(j.first_seen_at)}{j.deadline ? ` · deadline ${fmtDate(j.deadline)}` : ''}</small>
      </div>
      <div className="job-actions">
        {j.match && <Tag good={['excellent', 'strong'].includes(j.match.category)}>{j.match.score}% {j.match.category}</Tag>}
        <button className="secondary small" onClick={onOpen}>Details</button>
        <button className="secondary small" onClick={() => act('save')}>{j.saved ? 'Saved ✓' : 'Save'}</button>
        <button className="secondary small" onClick={() => act('dismiss')}>Dismiss</button>
      </div>
    </article>
  )
}

export function JobDrawer({ id, onClose, onChange }: { id: string | null; onClose: () => void; onChange: () => void }) {
  const nav = useNavigate()
  const [job, setJob] = useState<any>(null); const [match, setMatch] = useState<any>(null); const [similar, setSimilar] = useState<any[]>([]); const [err, setErr] = useState(''); const [note, setNote] = useState('')
  useEffect(() => {
    if (!id) return
    setJob(null); setMatch(null); setErr('')
    api(`/jobs/${id}`).then((j) => { setJob(j); setNote(j.note || '') }).catch((e) => setErr(msg(e)))
    api(`/matches/${id}`).then((m) => setMatch(m.match)).catch(() => setMatch(null))
    api(`/jobs/${id}/similar`).then(setSimilar).catch(() => setSimilar([]))
  }, [id])
  const start = async () => { try { await api('/applications', { method: 'POST', body: { job_id: id } }); nav('/applications') } catch (e) { setErr(msg(e)) } }
  const saveNote = async () => { await api(`/jobs/${id}/save`, { method: 'POST', body: { note } }); onChange() }
  return (
    <Drawer open={!!id} onClose={onClose} title={job?.title || 'Job'}>
      <ErrorBox text={err} />{!job && !err && <Loading />}
      {job && <>
        <p className="job-meta">{[job.company, job.location, job.work_mode && label(job.work_mode), salary(job)].filter(Boolean).join(' · ')}</p>
        <div className="chips">{job.skills.map((s: string) => <Tag key={s} good={match?.matched_skills?.includes(s)}>{s}</Tag>)}</div>
        {match && <div className="panel tight"><b>{match.score}% — {match.category}</b><p>{match.explanation}</p>{match.concerns.map((c: string) => <p key={c} className="warn">⚠ {c}</p>)}
          <small className="muted">{match.method_note}</small></div>}
        {job.requirements?.length > 0 && <><h4>Requirements</h4><ul>{job.requirements.map((r: string, i: number) => <li key={i}>{r}</li>)}</ul></>}
        {job.responsibilities?.length > 0 && <><h4>Responsibilities</h4><ul>{job.responsibilities.map((r: string, i: number) => <li key={i}>{r}</li>)}</ul></>}
        <h4>Description</h4><p className="prewrap">{job.description.slice(0, 4000)}</p>
        <p className="muted">Source: {job.sources.map((s: any) => s.name).join(', ')} · extracted by {job.extraction_method}</p>
        <label>Private note<textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} /></label>
        <div className="row-actions"><button className="primary small" onClick={start}>Start application</button><button className="secondary small" onClick={saveNote}>Save note</button>
          {job.application_url && <a className="secondary small" href={job.application_url} target="_blank" rel="noopener noreferrer">Open original posting ↗</a>}</div>
        {similar.length > 0 && <><h4>Similar jobs</h4>{similar.map((s) => <p key={s.id}>{s.title} <span className="muted">· {s.company}</span></p>)}</>}
      </>}
    </Drawer>
  )
}

export function Discover() {
  const [f, setF] = useState({ q: '', work_mode: '', category: '', sort: 'newest', min_score: '', saved_only: false })
  const [items, setItems] = useState<any[]>([]); const [total, setTotal] = useState(0); const [loading, setLoading] = useState(true); const [err, setErr] = useState(''); const [open, setOpen] = useState<string | null>(null)
  const query = useCallback((offset: number) => { const p = new URLSearchParams({ limit: '20', offset: String(offset), sort: f.sort }); (['q', 'work_mode', 'category', 'min_score'] as const).forEach((k) => f[k] && p.set(k, f[k])); if (f.saved_only) p.set('saved_only', 'true'); return '/jobs?' + p }, [f])
  const load = useCallback(async (append = false) => {
    setLoading(true)
    try { const d = await api(query(append ? items.length : 0)); setItems(append ? [...items, ...d.items] : d.items); setTotal(d.total); setErr('') } catch (e) { setErr(msg(e)) } finally { setLoading(false) }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query])
  useEffect(() => { const t = setTimeout(() => load(false), 250); return () => clearTimeout(t) }, [load])
  const set = (k: string, v: any) => setF((s) => ({ ...s, [k]: v }))
  return (
    <Page eyebrow="DISCOVER" title="Jobs from your sources" intro={`${total} job${total === 1 ? '' : 's'} found through the sources you connected.`}>
      <div className="search-row"><div className="search-box"><Search size={15} /><input placeholder="Search title, company or description" value={f.q} onChange={(e) => set('q', e.target.value)} aria-label="Search jobs" /></div></div>
      <div className="filters">
        <select value={f.work_mode} onChange={(e) => set('work_mode', e.target.value)} aria-label="Work mode"><option value="">Any work mode</option><option value="remote">Remote</option><option value="hybrid">Hybrid</option><option value="onsite">Onsite</option></select>
        <select value={f.category} onChange={(e) => set('category', e.target.value)} aria-label="Category"><option value="">Any category</option>{['software_development', 'customer_support', 'virtual_assistant', 'content_writing', 'social_media', 'digital_marketing', 'executive_assistant', 'design', 'data', 'sales'].map((c) => <option key={c} value={c}>{label(c)}</option>)}</select>
        <select value={f.sort} onChange={(e) => set('sort', e.target.value)} aria-label="Sort"><option value="newest">Newest</option><option value="match">Best match</option><option value="salary">Highest salary</option></select>
        <select value={f.min_score} onChange={(e) => set('min_score', e.target.value)} aria-label="Minimum match"><option value="">Any match</option><option value="50">50%+</option><option value="70">70%+</option><option value="85">85%+</option></select>
        <label className="check-label"><input type="checkbox" checked={f.saved_only} onChange={(e) => set('saved_only', e.target.checked)} /> Saved only</label>
      </div>
      <ErrorBox text={err} />{loading && <Loading />}
      {!loading && items.length === 0 && !err && <Empty title="No jobs yet" body="Jobs appear here after one of your sources is scanned. Add an RSS feed, a careers page or a job board to get started." to="/sources" cta="Add a source" />}
      <div className="job-list">{items.map((j) => <JobCard key={j.id} j={j} onOpen={() => setOpen(j.id)} onChange={() => load(false)} />)}</div>
      {items.length < total && <button className="secondary" onClick={() => load(true)} disabled={loading}>Load more ({total - items.length} left)</button>}
      <JobDrawer id={open} onClose={() => setOpen(null)} onChange={() => load(false)} />
    </Page>
  )
}

export function Matches() {
  const [cat, setCat] = useState(''); const [items, setItems] = useState<any[] | null>(null); const [err, setErr] = useState(''); const [open, setOpen] = useState<string | null>(null); const [info, setInfo] = useState('')
  const load = useCallback(() => api('/matches?limit=50' + (cat ? `&category=${cat}` : '')).then((d) => setItems(d.items)).catch((e) => setErr(msg(e))), [cat])
  useEffect(() => { load() }, [load])
  const recompute = async () => { try { await api('/matches/recompute', { method: 'POST' }); setInfo('Re-scoring started. Refresh in a moment.') } catch (e) { setErr(msg(e)) } }
  return (
    <Page eyebrow="MATCHES" title="Ranked for your profile" intro="Scores come from transparent rules over your skills, experience, location and pay. Unknowns are never counted against a job."
      actions={<button className="secondary small" onClick={recompute}>Re-score all jobs</button>}>
      <div className="panel tight"><small>Heuristic scoring (heuristic-v1). It is explainable and deterministic, not an AI judgement. AI is only used to help read messy job posts and draft text when you configure a provider.</small></div>
      <div className="filters"><select value={cat} onChange={(e) => setCat(e.target.value)} aria-label="Category"><option value="">All matches</option><option value="excellent">Excellent</option><option value="strong">Strong</option><option value="moderate">Moderate</option><option value="low">Low</option></select></div>
      <ErrorBox text={err} />{info && <div className="notice">{info}</div>}{!items && <Loading />}
      {items?.length === 0 && <Empty title="No matches yet" body="Matches are created when jobs are discovered. Fill in your profile and skills first so scores mean something." to="/profile" cta="Complete your profile" />}
      {items?.map(({ job, match }) => (
        <article className="job-card col" key={job.id}>
          <div className="row-between"><h3 className="link" onClick={() => setOpen(job.id)}>{job.title} <span className="muted">· {job.company}</span></h3><Tag good={['excellent', 'strong'].includes(match.category)}>{match.score}% {match.category}</Tag></div>
          <div className="grid3">{Object.entries(match.breakdown).map(([k, v]: any) => <Bar key={k} label={label(k)} value={v.score} />)}</div>
          <div className="chips">{match.matched_skills.map((s: string) => <Tag key={s} good>{s}</Tag>)}{match.missing_skills.map((s: string) => <Tag key={s}>missing: {s}</Tag>)}</div>
          <p>{match.explanation}</p>{match.concerns.map((c: string) => <p key={c} className="warn">⚠ {c}</p>)}
          <small className="muted">Suggested CV: {match.suggested_resume?.title || 'none yet'} · Next: {match.next_action}</small>
        </article>
      ))}
      <JobDrawer id={open} onClose={() => setOpen(null)} onChange={load} />
    </Page>
  )
}
