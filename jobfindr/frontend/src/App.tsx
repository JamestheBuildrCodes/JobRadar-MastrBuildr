import { useState } from 'react'
import { BarChart3, Bell, KanbanSquare, LayoutDashboard, Menu, Radio, Search, Settings as Cog, Target, UserRound, Workflow } from 'lucide-react'
import { HashRouter, Navigate, NavLink, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { AuthProvider, useAuth } from './lib/auth'
import { Loading, useApi } from './components/ui'
import { Applications } from './pages/Applications'
import { Analytics } from './pages/Analytics'
import { Forgot, Login, Register, ResetPassword, VerifyEmail } from './pages/Auth'
import { Automation } from './pages/Automation'
import { Discover, Matches } from './pages/Discover'
import { Overview } from './pages/Overview'
import { Profile } from './pages/Profile'
import { Notifications, Settings } from './pages/Settings'
import { Sources } from './pages/Sources'

const NAV = [
  ['/', 'Overview', LayoutDashboard], ['/discover', 'Discover Jobs', Search], ['/matches', 'My Matches', Target], ['/sources', 'Sources', Radio], ['/profile', 'Career Profile', UserRound],
  ['/applications', 'Applications', KanbanSquare], ['/automation', 'Automation', Workflow], ['/analytics', 'Analytics', BarChart3], ['/settings', 'Settings', Cog],
] as const

function Shell() {
  const { user, loading, logout } = useAuth(); const [open, setOpen] = useState(false); const loc = useLocation()
  const unread = useApi<{ count: number }>(user ? '/notifications/unread-count' : null, [loc.pathname])
  if (loading) return <Loading />
  if (!user) return <Navigate to="/login" replace />
  return (
    <div className="app-shell">
      <aside className={'sidebar' + (open ? ' open' : '')}>
        <a className="brand" href="/"><span className="brand-mark" />job findr</a>
        <nav aria-label="Main">{NAV.map(([to, text, Icon]) => <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => (isActive ? 'active' : '')} onClick={() => setOpen(false)}><Icon size={15} /><span>{text}</span></NavLink>)}</nav>
        <div className="sidebar-bottom"><button className="logout" onClick={logout}>Sign out</button></div>
      </aside>
      <div className="main">
        <header className="topbar"><button className="icon-button mobile-menu" aria-label="Open menu" onClick={() => setOpen(!open)}><Menu size={16} /></button><span className="muted">{user.email}</span>
          <NavLink to="/notifications" className="icon-button bell" aria-label="Notifications"><Bell size={15} />{!!unread.data?.count && <b className="badge">{unread.data.count}</b>}</NavLink></header>
        <main className="content"><Outlet /></main>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <HashRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} /><Route path="/register" element={<Register />} /><Route path="/forgot" element={<Forgot />} />
          <Route path="/reset-password" element={<ResetPassword />} /><Route path="/verify-email" element={<VerifyEmail />} />
          <Route element={<Shell />}>
            <Route index element={<Overview />} /><Route path="discover" element={<Discover />} /><Route path="matches" element={<Matches />} /><Route path="sources" element={<Sources />} />
            <Route path="profile" element={<Profile />} /><Route path="applications" element={<Applications />} /><Route path="automation" element={<Automation />} />
            <Route path="analytics" element={<Analytics />} /><Route path="settings" element={<Settings />} /><Route path="notifications" element={<Notifications />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </HashRouter>
  )
}
