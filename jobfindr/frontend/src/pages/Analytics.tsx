import { useState } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Empty, ErrorBox, Loading, Page, Stat, label, useApi } from '../components/ui'

export const Rate = ({ r }: { r: any }) => (r.available ? `${Math.round(r.value * 100)}%` : 'n/a')
const GREEN = '#243b31', LIME = '#c9e66b'

export function Analytics() {
  const [days, setDays] = useState(30); const { data, error, loading } = useApi<any>(`/analytics/overview?days=${days}`)
  const d = data; const empty = d && d.kpis.jobs_discovered === 0 && Object.keys(d.applications_by_status).length === 0
  return (
    <Page eyebrow="ANALYTICS" title="How your search is going" intro="Every number is calculated from your own records. “n/a” means there is not enough data yet, which is different from zero."
      actions={<select value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Date range"><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option></select>}>
      <ErrorBox text={error} />{loading && !d && <Loading />}
      {d && <>
        {empty && <Empty title="Nothing to analyse yet" body="Charts fill in as sources are scanned and you track applications." to="/sources" cta="Add a source" />}
        <div className="stat-grid"><Stat label="Jobs discovered" value={d.kpis.jobs_discovered} note={`${d.kpis.new_today} new today`} /><Stat label="Relevant matches (70%+)" value={d.kpis.relevant_matches} note={`${d.kpis.high_priority} high priority`} /><Stat label="Applications submitted" value={d.kpis.applications_submitted} note={`${d.kpis.applications_in_progress} in progress`} /><Stat label="Interviews" value={d.kpis.interviews} note={`${d.kpis.offers} offers`} /></div>
        <div className="stat-grid"><Stat label="Response rate" value={<Rate r={d.rates.response_rate} />} note="responses ÷ submitted" /><Stat label="Interview rate" value={<Rate r={d.rates.interview_rate} />} note="interviews ÷ submitted" /><Stat label="Offer rate" value={<Rate r={d.rates.offer_rate} />} note="offers ÷ submitted" /><Stat label="Saved jobs" value={d.kpis.saved} /></div>
        <div className="panel chart"><h3>Jobs discovered per day</h3><ResponsiveContainer width="100%" height={240}><AreaChart data={d.jobs_over_time}><CartesianGrid stroke="#deddd3" vertical={false} /><XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(s: string) => s.slice(5)} /><YAxis allowDecimals={false} tick={{ fontSize: 10 }} width={28} /><Tooltip /><Area type="monotone" dataKey="jobs" stroke={GREEN} fill={LIME} fillOpacity={0.5} /></AreaChart></ResponsiveContainer></div>
        <div className="two-col">
          <div className="panel chart"><h3>Match distribution</h3>{Object.keys(d.match_distribution).length === 0 ? <p className="muted">No matches yet.</p> : <ResponsiveContainer width="100%" height={200}><BarChart data={['excellent', 'strong', 'moderate', 'low'].map((c) => ({ name: label(c), count: d.match_distribution[c] || 0 }))}><XAxis dataKey="name" tick={{ fontSize: 10 }} /><YAxis allowDecimals={false} width={28} tick={{ fontSize: 10 }} /><Tooltip /><Bar dataKey="count" fill={GREEN} /></BarChart></ResponsiveContainer>}</div>
          <div className="panel chart"><h3>Applications by status</h3>{Object.keys(d.applications_by_status).length === 0 ? <p className="muted">No applications yet.</p> : <ResponsiveContainer width="100%" height={200}><BarChart data={Object.entries(d.applications_by_status).map(([k, v]) => ({ name: label(k), count: v }))}><XAxis dataKey="name" tick={{ fontSize: 9 }} interval={0} angle={-20} height={50} /><YAxis allowDecimals={false} width={28} tick={{ fontSize: 10 }} /><Tooltip /><Bar dataKey="count" fill={GREEN} /></BarChart></ResponsiveContainer>}</div>
          <div className="panel"><h3>Sources by jobs found</h3>{d.jobs_by_source.length === 0 ? <p className="muted">No sources.</p> : d.jobs_by_source.map((s: any) => <div className="row-between line" key={s.source_id}><span>{s.name}</span><span className="muted">{s.jobs} jobs · {s.relevant} relevant</span></div>)}</div>
          <div className="panel"><h3>Most requested skills</h3>{d.top_skills.length === 0 ? <p className="muted">No data yet.</p> : d.top_skills.map((s: any) => <div className="row-between line" key={s.skill}><span>{s.skill}</span><span className="muted">{s.jobs} jobs · {s.you_have_it ? 'you have it' : 'not on your profile'}</span></div>)}</div>
        </div>
      </>}
    </Page>
  )
}
