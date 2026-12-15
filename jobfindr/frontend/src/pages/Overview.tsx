import { Link } from 'react-router-dom'
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis } from 'recharts'
import { useAuth } from '../lib/auth'
import { Empty, ErrorBox, Loading, Page, Stat, Tag, fmtDate, fmtTime, label, useApi } from '../components/ui'
import { Rate } from './Analytics'

export function Overview() {
  const { user } = useAuth(); const { data: d, error, loading } = useApi<any>('/analytics/overview?days=30'); const m = useApi<any>('/matches?limit=5'); const ap = useApi<any[]>('/approvals')
  const first = (user?.full_name || '').split(' ')[0]
  const fresh = d && d.kpis.jobs_discovered === 0 && d.source_health.length === 0
  return (
    <Page eyebrow="OVERVIEW" title={`Welcome${first ? ', ' + first : ''}`} intro="Your search at a glance, built from your own data.">
      <ErrorBox text={error} />{loading && <Loading />}
      {fresh && <div className="panel"><h3>Let’s get you set up</h3><ol className="steps"><li><Link to="/profile">Complete your career profile and upload a CV</Link></li><li><Link to="/sources">Add the job sources you already follow</Link></li><li><Link to="/automation">Choose how much to automate (approval is always required)</Link></li></ol></div>}
      {d && <>
        <div className="stat-grid"><Stat label="Jobs discovered" value={d.kpis.jobs_discovered} note={`${d.kpis.new_today} new today`} /><Stat label="Relevant matches" value={d.kpis.relevant_matches} note={`${d.kpis.high_priority} high priority`} /><Stat label="Applications in progress" value={d.kpis.applications_in_progress} note={`${d.kpis.applications_submitted} submitted`} /><Stat label="Interviews" value={d.kpis.interviews} note={`Response rate ${Rate({ r: d.rates.response_rate })}`} /></div>
        {(ap.data?.length || 0) > 0 && <div className="panel tight notice"><b>{ap.data!.length} application{ap.data!.length > 1 ? 's' : ''} waiting for your approval.</b> <Link to="/applications">Review now</Link></div>}
        <div className="panel chart"><h3>Activity, last 30 days</h3><ResponsiveContainer width="100%" height={180}><AreaChart data={d.jobs_over_time}><XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(s: string) => s.slice(5)} /><Tooltip /><Area dataKey="jobs" stroke="#243b31" fill="#c9e66b" fillOpacity={0.5} /></AreaChart></ResponsiveContainer></div>
        <div className="two-col">
          <div className="panel"><div className="row-between"><h3>Top matches</h3><Link className="text-link" to="/matches">All matches</Link></div>
            {m.data?.items.length === 0 ? <p className="muted">Matches appear once jobs are discovered and your profile is filled in.</p> : m.data?.items.map(({ job, match }: any) => <div className="row-between line" key={job.id}><span>{job.title} <span className="muted">· {job.company}</span></span><Tag good={['excellent', 'strong'].includes(match.category)}>{match.score}%</Tag></div>)}</div>
          <div className="panel"><div className="row-between"><h3>Source health</h3><Link className="text-link" to="/sources">Manage</Link></div>
            {d.source_health.length === 0 ? <Empty title="No sources" body="Add a feed or careers page to start discovering jobs." to="/sources" cta="Add a source" /> : d.source_health.map((s: any) => <div className="row-between line" key={s.source_id}><span>{s.name}<div className="muted">Last success {fmtTime(s.last_success_at)}</div></span><Tag good={s.status === 'active'}>{s.status}</Tag></div>)}</div>
          <div className="panel"><h3>Upcoming</h3>{d.upcoming.length === 0 ? <p className="muted">No deadlines or follow-ups in the next 14 days.</p> : d.upcoming.map((u: any, i: number) => <div className="row-between line" key={i}><span>{u.title} <span className="muted">· {u.company}</span></span><span className="muted">{label(u.type)} · {fmtDate(u.date)}</span></div>)}</div>
          <div className="panel"><h3>Recent activity</h3>{d.recent_activity.length === 0 ? <p className="muted">Nothing yet.</p> : d.recent_activity.map((a: any, i: number) => <p key={i} className="muted line">{fmtTime(a.at)} · {a.message}</p>)}</div>
        </div>
      </>}
    </Page>
  )
}
