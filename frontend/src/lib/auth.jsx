import { createContext, useContext, useState, useCallback, useEffect } from 'react'
import { authApi } from './api'

const AuthContext = createContext(null)

const TOKEN_KEY = 'tax360_token'
const USER_KEY  = 'tax360_user'

export function AuthProvider({ children }) {
  const [user,    setUser]    = useState(() => {
    try { return JSON.parse(localStorage.getItem(USER_KEY)) } catch { return null }
  })
  const [token,   setToken]   = useState(() => localStorage.getItem(TOKEN_KEY))
  const [loading, setLoading] = useState(false)
  const [error,   setError]   = useState(null)

  const isAuthenticated = Boolean(token && user)

  const login = useCallback(async (credentials) => {
    setLoading(true)
    setError(null)
    try {
      const data = await authApi.login(credentials)
      const { access_token, user: userData } = data
      localStorage.setItem(TOKEN_KEY, access_token)
      localStorage.setItem(USER_KEY, JSON.stringify(userData))
      setToken(access_token)
      setUser(userData)
      return { success: true }
    } catch (err) {
      const msg = err.response?.data?.detail || 'Invalid credentials. Please try again.'
      setError(msg)
      return { success: false, error: msg }
    } finally {
      setLoading(false)
    }
  }, [])

  const logout = useCallback(async () => {
    try { await authApi.logout() } catch { /* silent */ }
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
    setToken(null)
    setUser(null)
  }, [])

  // Verify token on mount
  useEffect(() => {
    if (token && !user) {
      authApi.me()
        .then(u => { setUser(u); localStorage.setItem(USER_KEY, JSON.stringify(u)) })
        .catch(() => { setToken(null); localStorage.removeItem(TOKEN_KEY) })
    }
  }, []) // eslint-disable-line

  return (
    <AuthContext.Provider value={{ user, token, isAuthenticated, loading, error, login, logout, setError }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
