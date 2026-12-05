import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { auth, type PublicUser, type SignupForm } from '../api'
import { AuthContext } from './context'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<PublicUser | null>(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    let alive = true
    // Always become ready, even if reading the session fails (treated as logged out).
    auth.currentUser()
      .then(u => { if (alive) setUser(u) })
      .catch(() => { if (alive) setUser(null) })
      .finally(() => { if (alive) setReady(true) })
    return () => { alive = false }
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const result = await auth.login(email, password)
    if (!('setup' in result)) setUser(result)
    return result
  }, [])
  const register = useCallback((form: SignupForm) => auth.register(form), [])
  const confirmSetup = useCallback(async (code: string) => {
    const u = await auth.confirmAuthenticator(code)
    setUser(u)
    return u
  }, [])
  const logout = useCallback(async () => {
    try {
      await auth.logout()
    } finally {
      setUser(null)
    }
  }, [])

  const value = useMemo(() => ({ user, ready, login, register, confirmSetup, logout }),
    [user, ready, login, register, confirmSetup, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
