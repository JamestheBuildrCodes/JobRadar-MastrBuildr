import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from 'react'
import { api, refreshSession, setOnExpired, setSession } from './api'

type User = { id: string; email: string; full_name: string; email_verified: boolean }
type Ctx = { user: User | null; loading: boolean; login: (e: string, p: string) => Promise<void>; register: (e: string, p: string, n: string) => Promise<void>; logout: () => Promise<void>; setUser: (u: User) => void }
const AuthContext = createContext<Ctx>(null as unknown as Ctx)
export const useAuth = () => useContext(AuthContext)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    setOnExpired(() => setUser(null))
    ;(async () => {
      if (await refreshSession()) { try { setUser(await api('/users/me')) } catch { setUser(null) } }
      setLoading(false)
    })()
  }, [])
  const start = (d: any) => { setSession(d.access_token); setUser(d.user) }
  const login = useCallback(async (email: string, password: string) => start(await api('/auth/login', { method: 'POST', body: { email, password } })), [])
  const register = useCallback(async (email: string, password: string, full_name: string) => start(await api('/auth/register', { method: 'POST', body: { email, password, full_name } })), [])
  const logout = useCallback(async () => { try { await api('/auth/logout', { method: 'POST', body: {} }) } finally { setSession(null); setUser(null) } }, [])
  return <AuthContext.Provider value={{ user, loading, login, register, logout, setUser }}>{children}</AuthContext.Provider>
}
