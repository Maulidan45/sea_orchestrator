import { createContext, useContext, useState, type ReactNode } from 'react'
import { api } from './api'

interface AuthState {
  token: string | null
  username: string | null
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('muse_token'))
  const [username, setUsername] = useState<string | null>(() =>
    localStorage.getItem('muse_username'),
  )

  async function login(user: string, pass: string) {
    const res = await api.login(user, pass)
    localStorage.setItem('muse_token', res.access_token)
    localStorage.setItem('muse_username', user)
    setToken(res.access_token)
    setUsername(user)
  }

  function logout() {
    localStorage.removeItem('muse_token')
    localStorage.removeItem('muse_username')
    setToken(null)
    setUsername(null)
  }

  return (
    <AuthContext.Provider value={{ token, username, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
