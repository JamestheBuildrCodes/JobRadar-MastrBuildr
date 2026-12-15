import { FormEvent, useState } from 'react'
import { api } from '../lib/api'
import { Drawer, Empty, ErrorBox, Loading, Page, Tag, fmtDate, fmtTime, label, msg, useApi } from '../components/ui'

export const STATUSES = ['interested', 'preparing', 'awaiting_approval', 'ready_to_submit', 'submitted', 'assessment', 'interview', 'offer', 'rejected', 'withdrawn', 'archived']

function Approvals({ onChange }: { onChange: () => void }) {
  const { data, reload } = useApi<any[]>('/approvals'); const [err, setErr] = useState(''); const [open, setOpen] = useState<string | null>(null)
  const decide = async (id: string, what: 'approve' | 'reject') => { try { await api(`/approvals/${id}/${what}`, { method: 'POST', body: {} }); reload(); onChange() } catch (e) { setErr(msg(e)) } }
  return (
    <div className="panel"><div className="row-between"><h3>Approval queue <span className="muted">{data?.length ?? 0}</span></h3></div>
      <p>Nothing is submitted for you. Approving marks a package ready; you then apply on the employer&apos;s page and confirm it here.</p><ErrorBox text={err} />
      {data?.length === 0 && <p className="muted">Nothing waiting for your review.</p>}
      {data?.map((r) => (
        <div key={r.id} className="line">
          <div className="row-between"><span><b>{r.package.position}</b> · {r.package.company}{r.package.match && <> · <Tag good>{r.package.match.score}% match</Tag></>}</span>
            <span className="row-actions"><button className="secondary small" onClick={() => setOpen(open === r.id ? null : r.id)}>{open === r.id ? 'Hide' : 'Review package'}</button><button className="primary small" onClick={() => decide(r.id, 'approve')}>Approve</button><button className="secondary small" onClick={() => decide(r.id, 'reject')}>Send back</button></span></div>
          {open === r.id && <div className="package"><p><b>CV:</b> {r.package.resume?.title || 'none selected'} · <b>Destination:</b> {r.destination ? <a href={r.destination} target="_blank" rel="noopener noreferrer">{r.destination}</a> : 'not set'}</p>
            {r.package.match && <p>{r.package.match.explanation}</p>}<b>Cover letter</b><p className="prewrap">{r.package.cover_letter || '—'}</p>
            <b>Answers</b>{r.package.answers.map((a: any, i: number) => <p key={i}><span className="muted">{a.question}</span><br />{a.answer || <em className="warn">needs your input</em>}</p>)}</div>}
        </div>
      ))}
    </div>
  )
}

function AppDrawer({ id, onClose, onChange }: { id: string | null; onClose: () => void; onChange: () => void }) {
  const { data, error, reload } = useApi<any>(id ? `/applications/${id}` : null); const [err, setErr] = useState(''); const [info, setInfo] = useState('')
  const run = async (fn: () => Promise<any>, ok = '') => { setErr(''); setInfo(''); try { await fn(); if (ok) setInfo(ok); reload(); onChange() } catch (e) { setErr(msg(e)) } }
  const save = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); const f = new FormData(e.currentTarget); run(() => api(`/applications/${id}`, { method: 'PATCH', body: { cover_letter: f.get('cover'), application_email: f.get('email'), notes: f.get('notes'), follow_up_on: f.get('follow') || null, application_url: f.get('url') || undefined } }), 'Saved.') }
  const a = data
  return (
    <Drawer open={!!id} onClose={onClose} title={a ? `${a.position} · ${a.company}` : 'Application'}>
      <ErrorBox text={err || error} />{info && <div className="notice">{info}</div>}{!a && !error && <Loading />}
      {a && <>
        <p><Tag good={a.status === 'ready_to_submit'}>{label(a.status)}</Tag> {a.prepared_by === 'automation' && <Tag>prepared by automation</Tag>} {a.submitted_at && <span className="muted">Submitted {fmtDate(a.submitted_at)}</span>}</p>
        {a.missing_info.length > 0 && <div className="panel tight"><b>Still missing</b><p className="warn">{a.missing_info.join(' · ')}</p></div>}
        <div className="row-actions">
          <button className="secondary small" onClick={() => run(() => api(`/applications/${id}/prepare`, { method: 'POST' }), 'Draft materials prepared. Review and edit them before approval.')}>Prepare materials</button>
          <button className="secondary small" disabled={!!a.pending_approval_id || a.status === 'submitted'} onClick={() => run(() => api(`/applications/${id}/submit-for-approval`, { method: 'POST' }), 'Placed in the approval queue.')}>Send for approval</button>
          <button className="primary small" onClick={() => { if (window.confirm('Only confirm if you have actually submitted this application on the employer’s site.')) run(() => api(`/applications/${id}/confirm-submitted`, { method: 'POST', body: { confirm: true } }), 'Recorded as submitted.') }}>I submitted this</button>
        </div>
        <form className="profile-form" onSubmit={save} key={a.updated_at}>
          <label>Cover letter (draft: check every line is true before using it)<textarea name="cover" rows={9} defaultValue={a.cover_letter} /></label>
          <label>Application email<textarea name="email" rows={4} defaultValue={a.application_email} /></label>
          <label>Application URL<input name="url" defaultValue={a.application_url} /></label>
          <label>Follow-up date<input name="follow" type="date" defaultValue={a.follow_up_on || ''} /></label>
          <label>Notes &amp; interview details<textarea name="notes" rows={3} defaultValue={a.notes} /></label>
          <button className="primary small">Save changes</button>
        </form>
        <h4>Answers</h4>
        {a.answers.map((x: any) => (
          <form key={x.id} className="profile-form" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); run(() => api(`/applications/${id}/answers/${x.id}`, { method: 'PUT', body: { question: x.question, answer: f.get('answer'), verified: true } })) }}>
            <label>{x.question} {x.source === 'profile' && <Tag good>from your profile</Tag>} {x.source === 'needs_input' && <Tag>needs your input</Tag>}<input name="answer" defaultValue={x.answer} /></label>
          </form>
        ))}
        <h4>Activity</h4>{a.events.map((e: any, i: number) => <p className="muted" key={i}>{fmtTime(e.at)} · {e.to_status ? label(e.to_status) + ' · ' : ''}{e.message || label(e.kind)}</p>)}
      </>}
    </Drawer>
  )
}

export function Applications() {
  const { data, error, loading, reload } = useApi<any>('/applications?limit=100'); const [open, setOpen] = useState<string | null>(null); const [err, setErr] = useState(''); const [adding, setAdding] = useState(false); const [view, setView] = useState<'board' | 'table'>('board'); const [q, setQ] = useState('')
  const items: any[] = (data?.items || []).filter((a: any) => !q || (a.company + a.position).toLowerCase().includes(q.toLowerCase()))
  const move = async (id: string, status: string) => { try { await api(`/applications/${id}/status`, { method: 'POST', body: { status } }); setErr(''); reload() } catch (e) { setErr(msg(e)) } }
  const add = async (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); const f = new FormData(e.currentTarget); try { await api('/applications', { method: 'POST', body: { company: f.get('company'), position: f.get('position') } }); setAdding(false); reload() } catch (x) { setErr(msg(x)) } }
  const Card = ({ a }: { a: any }) => (
    <div className="kcard"><button className="lk" onClick={() => setOpen(a.id)}>{a.position}</button><div className="muted">{a.company}</div>{a.follow_up_on && <div className="muted">Follow up {fmtDate(a.follow_up_on)}</div>}
      <select aria-label={`Status for ${a.position}`} value={a.status} onChange={(e) => move(a.id, e.target.value)}>{STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</select></div>
  )
  return (
    <Page eyebrow="APPLICATIONS" title="Every application, in order" intro="Move cards between stages, keep notes, and approve prepared packages."
      actions={<><button className="secondary small" onClick={() => setView(view === 'board' ? 'table' : 'board')}>{view === 'board' ? 'Table view' : 'Board view'}</button><button className="primary small" onClick={() => setAdding(!adding)}>Add application</button></>}>
      <ErrorBox text={err || error} />
      {adding && <form className="panel inline-add wrap" onSubmit={add}><input name="company" placeholder="Company" required aria-label="Company" /><input name="position" placeholder="Position" required aria-label="Position" /><button className="primary small">Add</button></form>}
      <Approvals onChange={reload} />
      <div className="search-row"><div className="search-box"><input placeholder="Filter by company or role" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter applications" /></div></div>
      {loading && <Loading />}
      {data && items.length === 0 && <Empty title="No applications yet" body="Start one from a job in Discover, or add one you already made." to="/discover" cta="Find jobs" />}
      {view === 'board' ? <div className="kanban">{STATUSES.filter((s) => s !== 'archived' || items.some((a) => a.status === s)).map((s) => <div className="kcol" key={s}><h4>{label(s)} <span className="muted">{items.filter((a) => a.status === s).length}</span></h4>{items.filter((a) => a.status === s).map((a) => <Card key={a.id} a={a} />)}</div>)}</div>
        : <div className="table-wrap"><table><thead><tr><th>Role</th><th>Company</th><th>Status</th><th>Follow-up</th><th>Updated</th></tr></thead><tbody>{items.map((a) => <tr key={a.id}><td><button className="lk" onClick={() => setOpen(a.id)}>{a.position}</button></td><td>{a.company}</td><td>{label(a.status)}</td><td>{fmtDate(a.follow_up_on)}</td><td>{fmtDate(a.updated_at)}</td></tr>)}</tbody></table></div>}
      <AppDrawer id={open} onClose={() => setOpen(null)} onChange={reload} />
    </Page>
  )
}
