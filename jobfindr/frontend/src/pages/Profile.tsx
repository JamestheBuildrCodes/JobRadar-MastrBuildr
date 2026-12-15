import { FormEvent, useState } from 'react'
import { api, download } from '../lib/api'
import { Drawer, Empty, ErrorBox, Loading, Page, Tag, fmtDate, label, msg, useApi } from '../components/ui'

type F = { k: string; label: string; type?: string; required?: boolean }
function ChildList({ title, path, fields, summary }: { title: string; path: string; fields: F[]; summary: (i: any) => string }) {
  const { data, reload } = useApi<any[]>(`/profile/${path}`); const [err, setErr] = useState(''); const [show, setShow] = useState(false)
  const add = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const f = new FormData(e.currentTarget); const body: any = {}
    fields.forEach((x) => { const v = f.get(x.k); if (v !== null && v !== '') body[x.k] = x.type === 'number' ? Number(v) : v })
    try { await api(`/profile/${path}`, { method: 'POST', body }); setShow(false); setErr(''); reload() } catch (x) { setErr(msg(x)) }
  }
  return (
    <div className="panel">
      <div className="row-between"><h3>{title}</h3><button className="secondary small" onClick={() => setShow(!show)}>{show ? 'Cancel' : 'Add'}</button></div>
      <ErrorBox text={err} />
      {show && <form className="profile-form" onSubmit={add}>{fields.map((x) => <label key={x.k}>{x.label}<input name={x.k} type={x.type || 'text'} required={x.required} /></label>)}<button className="primary small">Save</button></form>}
      {data?.length === 0 && !show && <p className="muted">Nothing added yet.</p>}
      {data?.map((i) => <div className="row-between line" key={i.id}><span>{summary(i)}</span><button className="icon-button" aria-label="Delete" onClick={async () => { await api(`/profile/${path}/${i.id}`, { method: 'DELETE' }); reload() }}>✕</button></div>)}
    </div>
  )
}

function Skills() {
  const { data, reload } = useApi<any[]>('/profile/skills'); const [err, setErr] = useState('')
  const add = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const form = e.currentTarget; const f = new FormData(form)
    try { await api('/profile/skills', { method: 'POST', body: { name: f.get('name'), level: f.get('level') ? Number(f.get('level')) : undefined } }); form.reset(); setErr(''); reload() } catch (x) { setErr(msg(x)) }
  }
  return (
    <div className="panel"><h3>Skills</h3><ErrorBox text={err} />
      <div className="chips">{data?.map((s) => <span key={s.id} className="chip">{s.name}{s.level ? ` · ${s.level}/5` : ''}<button aria-label={`Remove ${s.name}`} onClick={async () => { await api(`/profile/skills/${s.id}`, { method: 'DELETE' }); reload() }}>✕</button></span>)}</div>
      <form className="inline-add" onSubmit={add}><input name="name" placeholder="Add a skill" required aria-label="Skill name" /><select name="level" aria-label="Level"><option value="">Level</option>{[1, 2, 3, 4, 5].map((n) => <option key={n}>{n}</option>)}</select><button className="primary small">Add</button></form>
    </div>
  )
}

const CATS = ['software_development', 'customer_support', 'virtual_assistant', 'content_writing', 'social_media', 'digital_marketing', 'executive_assistant', 'design', 'data', 'sales', 'other']

function Cvs() {
  const { data, reload, error } = useApi<any[]>('/cvs'); const [err, setErr] = useState(''); const [rev, setRev] = useState<{ id: string; n: number } | null>(null); const [busy, setBusy] = useState(false)
  const upload = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const form = e.currentTarget; setBusy(true); setErr('')
    try { await api('/cvs', { method: 'POST', form: new FormData(form) }); form.reset(); reload() } catch (x) { setErr(msg(x)) } finally { setBusy(false) }
  }
  const guard = async (fn: () => Promise<any>) => { try { await fn(); reload() } catch (x) { setErr(msg(x)) } }
  return (
    <div className="panel resume-panel"><h3>CV library</h3><p>Keep a CV for each kind of role. Files are never overwritten: uploading again adds a new version.</p>
      <ErrorBox text={err || error || ''} />
      <form className="inline-add wrap" onSubmit={upload}><input name="title" placeholder="Title, e.g. Technical CV" aria-label="CV title" /><select name="category" aria-label="Category" defaultValue="other">{CATS.map((c) => <option key={c} value={c}>{label(c)}</option>)}</select><input name="file" type="file" accept=".pdf,.docx" required aria-label="CV file" /><button className="primary small" disabled={busy}>{busy ? 'Uploading…' : 'Upload'}</button></form>
      {data?.length === 0 && <Empty title="No CVs yet" body="Upload a PDF or DOCX. Job Findr reads it, shows what it found, and only imports what you confirm." />}
      {data?.map((c) => (
        <div className="row-between line" key={c.id}>
          <div><b>{c.title}</b> {c.is_default && <Tag good>default</Tag>} <Tag>{label(c.category)}</Tag>
            <div className="muted">{c.current_version ? `v${c.current_version.version_no} · ${c.current_version.filename} · ${Math.round(c.current_version.size_bytes / 1024)} KB · ${fmtDate(c.current_version.uploaded_at)} · ${c.current_version.parse_status}` : ''}</div></div>
          <div className="row-actions">
            <select aria-label="Category" value={c.category} onChange={(e) => guard(() => api(`/cvs/${c.id}`, { method: 'PATCH', body: { category: e.target.value } }))}>{CATS.map((x) => <option key={x} value={x}>{label(x)}</option>)}</select>
            <button className="secondary small" onClick={() => setRev({ id: c.id, n: c.current_version.version_no })}>Review</button>
            <button className="secondary small" onClick={() => download(`/cvs/${c.id}/versions/${c.current_version.version_no}/download`, c.current_version.filename).catch((x) => setErr(msg(x)))}>Download</button>
            {!c.is_default && <button className="secondary small" onClick={() => guard(() => api(`/cvs/${c.id}`, { method: 'PATCH', body: { is_default: true } }))}>Make default</button>}
            <button className="secondary small" onClick={() => guard(() => api(`/cvs/${c.id}`, { method: 'DELETE' }))}>Delete</button>
          </div>
        </div>
      ))}
      <CvReview target={rev} onClose={() => setRev(null)} onDone={reload} />
    </div>
  )
}

function CvReview({ target, onClose, onDone }: { target: { id: string; n: number } | null; onClose: () => void; onDone: () => void }) {
  const { data, error, reload } = useApi<any>(target ? `/cvs/${target.id}/versions/${target.n}` : null); const [msgText, setMsg] = useState(''); const [err, setErr] = useState('')
  const save = async (e: FormEvent<HTMLFormElement>, importIt: boolean) => {
    e.preventDefault(); const f = new FormData(e.currentTarget.form as HTMLFormElement)
    try {
      await api(`/cvs/${target!.id}/versions/${target!.n}/parsed`, { method: 'PUT', body: { name: f.get('name'), email: f.get('email'), phone: f.get('phone'), summary: f.get('summary'), skills: String(f.get('skills')).split(',').map((s) => s.trim()).filter(Boolean), links: data.parsed.links || [], years_experience: data.parsed.years_experience } })
      if (importIt) { const r = await api(`/cvs/${target!.id}/versions/${target!.n}/import`, { method: 'POST' }); setMsg(`Imported ${r.skills_added} skills and ${r.links_added} links into your profile.`) } else setMsg('Corrections saved.')
      reload(); onDone()
    } catch (x) { setErr(msg(x)) }
  }
  const p = data?.parsed || {}
  return (
    <Drawer open={!!target} onClose={onClose} title="Review extracted data">
      <ErrorBox text={err || error} />{!data && !error && <Loading />}
      {data && (data.parse_status === 'pending' ? <p>Still reading this file… check again in a moment. <button className="secondary small" onClick={reload}>Refresh</button></p> : data.parse_status === 'failed' ? <><p className="error">Could not read this file: {data.parse_error}</p><button className="secondary small" onClick={async () => { try { await api(`/cvs/${target!.id}/versions/${target!.n}/retry-parse`, { method: 'POST' }); setErr(''); reload() } catch (x) { setErr(msg(x)) } }}>Retry parsing</button></> :
        <form className="profile-form">
          <p className="muted">This was extracted automatically and may be wrong. Fix anything, then import it into your profile. Nothing is changed until you import.</p>
          {(p.warnings || []).map((w: string) => <p key={w} className="warn">⚠ {w}</p>)}
          <label>Name<input name="name" defaultValue={p.name} /></label><label>Email<input name="email" defaultValue={p.email} /></label><label>Phone<input name="phone" defaultValue={p.phone} /></label>
          <label>Summary<textarea name="summary" defaultValue={p.summary} rows={3} /></label><label>Skills (comma separated)<textarea name="skills" defaultValue={(p.skills || []).join(', ')} rows={3} /></label>
          {msgText && <div className="notice">{msgText}</div>}
          <div className="row-actions"><button className="secondary small" onClick={(e) => { e.preventDefault(); save(e as any, false) }}>Save corrections</button><button className="primary small" onClick={(e) => { e.preventDefault(); save(e as any, true) }}>Confirm &amp; import</button></div>
        </form>)}
    </Drawer>
  )
}

export function Profile() {
  const { data, error, loading, reload } = useApi<any>('/profile'); const [err, setErr] = useState(''); const [saved, setSaved] = useState(false)
  const save = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const f = new FormData(e.currentTarget); setSaved(false)
    const list = (k: string) => String(f.get(k) || '').split(',').map((s) => s.trim()).filter(Boolean); const num = (k: string) => (f.get(k) ? Number(f.get(k)) : null)
    try {
      await api('/profile', { method: 'PUT', body: { headline: f.get('headline'), summary: f.get('summary'), phone: f.get('phone'), location: f.get('location'), country: f.get('country'), years_experience: num('years'), seniority: f.get('seniority'),
        desired_roles: list('roles'), preferred_locations: list('locations'), remote_preference: f.get('remote'), employment_types: list('types'), salary_min: num('smin'), salary_max: num('smax'), salary_currency: f.get('cur') || 'USD' } })
      setSaved(true); setErr(''); reload()
    } catch (x) { setErr(msg(x)) }
  }
  const p = data || {}
  return (
    <Page eyebrow="CAREER PROFILE" title="Your career identity" intro="Matching and application drafts only ever use what you enter or confirm here.">
      <ErrorBox text={err || error} />{loading && <Loading />}
      {data && (
        <div className="profile-grid">
          <form className="panel profile-form" onSubmit={save} key={data.updated_at}>
            <h3>Professional profile</h3>
            <label>Headline<input name="headline" defaultValue={p.headline} maxLength={200} placeholder="e.g. Customer support specialist" /></label>
            <label>Summary<textarea name="summary" defaultValue={p.summary} rows={4} /></label>
            <div className="grid2"><label>Location<input name="location" defaultValue={p.location} /></label><label>Country<input name="country" defaultValue={p.country} /></label><label>Phone<input name="phone" defaultValue={p.phone} /></label>
              <label>Years of experience<input name="years" type="number" step="0.5" min={0} max={60} defaultValue={p.years_experience ?? ''} /></label>
              <label>Seniority<select name="seniority" defaultValue={p.seniority}><option value="">Not set</option><option value="junior">Junior</option><option value="mid">Mid</option><option value="senior">Senior</option><option value="lead">Lead</option></select></label>
              <label>Remote preference<select name="remote" defaultValue={p.remote_preference}><option value="any">Any</option><option value="remote_only">Remote only</option><option value="hybrid">Hybrid</option><option value="onsite">Onsite</option></select></label></div>
            <label>Roles you want (comma separated)<input name="roles" defaultValue={(p.desired_roles || []).join(', ')} /></label>
            <label>Preferred locations (comma separated)<input name="locations" defaultValue={(p.preferred_locations || []).join(', ')} /></label>
            <label>Employment types (full_time, part_time, contract, internship, temporary, freelance)<input name="types" defaultValue={(p.employment_types || []).join(', ')} /></label>
            <div className="grid3"><label>Minimum salary / year<input name="smin" type="number" min={0} defaultValue={p.salary_min ?? ''} /></label><label>Maximum<input name="smax" type="number" min={0} defaultValue={p.salary_max ?? ''} /></label><label>Currency<input name="cur" defaultValue={p.salary_currency} maxLength={3} /></label></div>
            <div className="row-actions"><button className="primary">Save profile</button><button type="reset" className="secondary">Discard changes</button>{saved && <span className="muted">Saved ✓ Re-score your jobs from Matches.</span>}</div>
          </form>
          <div className="stack"><Skills />
            <ChildList title="Experience" path="experiences" fields={[{ k: 'company', label: 'Company', required: true }, { k: 'title', label: 'Role', required: true }, { k: 'start_date', label: 'Start', type: 'date' }, { k: 'end_date', label: 'End', type: 'date' }, { k: 'description', label: 'Responsibilities' }]} summary={(i) => `${i.title} · ${i.company} (${i.start_date?.slice(0, 4) || '?'}–${i.end_date?.slice(0, 4) || 'now'})`} />
            <ChildList title="Education" path="education" fields={[{ k: 'institution', label: 'Institution', required: true }, { k: 'qualification', label: 'Qualification', required: true }, { k: 'start_year', label: 'From', type: 'number' }, { k: 'end_year', label: 'To', type: 'number' }]} summary={(i) => `${i.qualification} · ${i.institution}`} />
            <ChildList title="Certifications" path="certifications" fields={[{ k: 'name', label: 'Name', required: true }, { k: 'issuer', label: 'Issuer' }]} summary={(i) => `${i.name}${i.issuer ? ' · ' + i.issuer : ''}`} />
            <ChildList title="Projects" path="projects" fields={[{ k: 'name', label: 'Name', required: true }, { k: 'description', label: 'Description' }, { k: 'url', label: 'URL (https://…)' }]} summary={(i) => i.name} />
            <ChildList title="Links" path="links" fields={[{ k: 'kind', label: 'Type (linkedin, github, website, portfolio, other)' }, { k: 'url', label: 'URL (https://…)', required: true }]} summary={(i) => `${i.kind}: ${i.url}`} />
          </div>
        </div>
      )}
      <Cvs />
    </Page>
  )
}
