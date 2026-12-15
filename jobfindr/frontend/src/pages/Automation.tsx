import { FormEvent, useState } from 'react'
import { api } from '../lib/api'
import { Empty, ErrorBox, Loading, Page, Tag, fmtTime, label, msg, useApi } from '../components/ui'

const Check = ({ name, text, defaultChecked }: { name: string; text: string; defaultChecked?: boolean }) => <label className="check-label"><input type="checkbox" name={name} defaultChecked={defaultChecked} /> {text}</label>

export function Automation() {
  const rules = useApi<any[]>('/automation/rules'); const caps = useApi<any>('/automation/capabilities'); const hist = useApi<any[]>('/automation/history'); const [err, setErr] = useState('')
  const list = (v: FormDataEntryValue | null) => String(v || '').split(',').map((s) => s.trim()).filter(Boolean)
  const add = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const form = e.currentTarget; const f = new FormData(form); const on = (k: string) => f.get(k) === 'on'
    try { await api('/automation/rules', { method: 'POST', body: { name: f.get('name'), config: { auto_scan: on('auto_scan'), auto_match: on('auto_match'), auto_notify: on('auto_notify'), auto_prepare: on('auto_prepare'), min_score_prepare: Number(f.get('min')), remote_only: on('remote_only'), keywords: list(f.get('keywords')), excluded_keywords: list(f.get('excluded')) } } }); form.reset(); setErr(''); rules.reload() } catch (x) { setErr(msg(x)) }
  }
  const patch = async (id: string, body: any) => { try { await api(`/automation/rules/${id}`, { method: 'PATCH', body }); rules.reload() } catch (x) { setErr(msg(x)) } }
  return (
    <Page eyebrow="AUTOMATION" title="Let it work while you don’t" intro="Rules decide what is scanned, matched and prepared. Preparation always ends in your approval queue.">
      <div className="panel tight status-banner"><Tag good>Approval required</Tag> <span>{caps.data?.note || 'Applications are prepared for your review and are never submitted for you.'}</span>{caps.data && caps.data.submission_integrations.length === 0 && <small className="muted"> Direct submission integrations: none available.</small>}</div>
      <ErrorBox text={err || rules.error} />
      <form className="panel profile-form" onSubmit={add}><h3>New rule</h3>
        <div className="grid2"><label>Name<input name="name" required defaultValue="My rule" /></label><label>Prepare applications at or above match<input name="min" type="number" min={0} max={100} defaultValue={80} /></label>
          <label>Only if the job mentions (comma separated)<input name="keywords" placeholder="python, support" /></label><label>Never if it mentions<input name="excluded" placeholder="unpaid, commission only" /></label></div>
        <div className="checks"><Check name="auto_scan" text="Scan my sources automatically" defaultChecked /><Check name="auto_match" text="Match new jobs automatically" defaultChecked /><Check name="auto_notify" text="Notify me about strong matches" defaultChecked /><Check name="auto_prepare" text="Prepare application drafts for approval" /><Check name="remote_only" text="Remote jobs only" /></div>
        <button className="primary small">Create rule</button></form>
      {rules.loading && <Loading />}
      {rules.data?.length === 0 && <Empty title="No rules yet" body="Without rules, sources are still scanned and jobs matched using defaults. Add a rule to control notifications and drafting." />}
      {rules.data?.map((r) => (
        <div className="source-row" key={r.id}><div className="source-info"><b>{r.name}</b><div className="muted">{[r.config.auto_scan && 'scan', r.config.auto_match && 'match', r.config.auto_notify && 'notify', r.config.auto_prepare && `prepare ≥ ${r.config.min_score_prepare}%`, r.config.remote_only && 'remote only'].filter(Boolean).join(' · ')}{r.config.keywords.length ? ` · must mention: ${r.config.keywords.join(', ')}` : ''}{r.config.excluded_keywords.length ? ` · excludes: ${r.config.excluded_keywords.join(', ')}` : ''}</div></div>
          <Tag good={r.enabled}>{r.enabled ? 'on' : 'off'}</Tag><button className="secondary small" onClick={() => patch(r.id, { enabled: !r.enabled })}>{r.enabled ? 'Turn off' : 'Turn on'}</button>
          <button className="secondary small" onClick={async () => { await api(`/automation/rules/${r.id}`, { method: 'DELETE' }); rules.reload() }}>Delete</button></div>
      ))}
      <div className="panel"><h3>Recent runs</h3>{hist.data?.length === 0 && <p className="muted">No scans have run yet.</p>}
        {hist.data?.map((h, i) => <div key={i} className="muted line">{fmtTime(h.at)} · {label(h.status)} · {h.items_seen} items · {h.jobs_created} new jobs{h.error ? ` · ${h.error}` : ''}</div>)}</div>
    </Page>
  )
}
