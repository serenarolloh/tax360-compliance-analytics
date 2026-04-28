import { useState, useEffect } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { Eye, EyeOff, AlertCircle, ArrowRight } from 'lucide-react'
import clsx from 'clsx'
import { useAuth } from '../lib/auth'

export default function LoginPage() {
  const { login, isAuthenticated, loading, error, setError } = useAuth()
  const navigate  = useNavigate()
  const location  = useLocation()
  const from      = location.state?.from?.pathname || '/dashboard'

  const [form,     setForm]     = useState({ username: '', password: '' })
  const [showPass, setShowPass] = useState(false)
  const [touched,  setTouched]  = useState({})

  useEffect(() => {
    if (isAuthenticated) navigate(from, { replace: true })
  }, [isAuthenticated, navigate, from])

  useEffect(() => { setError(null) }, [form, setError])

  async function handleSubmit(e) {
    e.preventDefault()
    setTouched({ username: true, password: true })
    if (!form.username || !form.password) return
    const result = await login(form)
    if (result.success) navigate(from, { replace: true })
  }

  const fieldErr = (name) => touched[name] && !form[name] ? 'Required' : null

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-navy-950 px-4">

      {/* Background decoration */}
      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        <div
          className="absolute -top-32 left-1/2 h-96 w-96 -translate-x-1/2 rounded-full opacity-8"
          style={{ background: 'radial-gradient(circle, rgba(90,138,60,0.12) 0%, transparent 70%)' }}
        />
        <div
          className="absolute bottom-0 left-0 h-px w-full opacity-30"
          style={{ background: 'linear-gradient(90deg, transparent, rgba(90,138,60,0.3), transparent)' }}
        />
        {/* Grid texture */}
        <svg className="absolute inset-0 h-full w-full opacity-[0.03]" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <pattern id="grid" x="0" y="0" width="32" height="32" patternUnits="userSpaceOnUse">
              <path d="M 32 0 L 0 0 0 32" fill="none" stroke="white" strokeWidth="0.5"/>
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#grid)" />
        </svg>
      </div>

      <div className="relative w-full max-w-sm animate-slide-up">

        {/* Wordmark */}
        <div className="mb-8 text-center">
          <div className="mb-4 inline-flex h-12 w-12 items-center justify-center rounded-xl bg-moss-600/15 border border-moss-600/30">
            <span className="font-display text-xl text-moss-400">T</span>
          </div>
          <h1 className="font-display text-3xl font-normal tracking-tight text-slate-100">
            Tax<span className="text-moss-400">360</span>
            <sup className="font-mono text-base text-moss-500">°</sup>
          </h1>
          <p className="mt-1.5 text-sm text-secondary">
            Compliance & Risk Analytics Platform
          </p>
          <div className="mx-auto mt-2 h-px w-12 bg-moss-600/30" />
        </div>

        {/* Card */}
        <div className="rounded-xl border border-white/8 bg-navy-900/80 p-8 shadow-panel backdrop-blur-sm">
          <h2 className="mb-6 text-base font-medium text-slate-200">Sign in to your account</h2>

          {/* Error */}
          {error && (
            <div className="mb-4 flex items-start gap-2.5 rounded-md border border-red-700/40 bg-red-950/30 px-3 py-2.5 text-sm text-red-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} noValidate className="space-y-4">
            {/* Username */}
            <div>
              <label className="mb-1.5 block text-xs font-medium text-secondary">
                Username / KRA ID
              </label>
              <input
                type="text"
                autoComplete="username"
                value={form.username}
                onChange={e => setForm(f => ({ ...f, username: e.target.value }))}
                onBlur={() => setTouched(t => ({ ...t, username: true }))}
                placeholder="e.g. KRA-12345 or admin"
                className={clsx(
                  'input-base',
                  fieldErr('username') && 'border-red-700/60 focus:border-red-500 focus:ring-red-500'
                )}
              />
              {fieldErr('username') && (
                <p className="mt-1 text-2xs text-red-400">{fieldErr('username')}</p>
              )}
            </div>

            {/* Password */}
            <div>
              <label className="mb-1.5 block text-xs font-medium text-secondary">
                Password
              </label>
              <div className="relative">
                <input
                  type={showPass ? 'text' : 'password'}
                  autoComplete="current-password"
                  value={form.password}
                  onChange={e => setForm(f => ({ ...f, password: e.target.value }))}
                  onBlur={() => setTouched(t => ({ ...t, password: true }))}
                  placeholder="••••••••"
                  className={clsx(
                    'input-base pr-10',
                    fieldErr('password') && 'border-red-700/60 focus:border-red-500 focus:ring-red-500'
                  )}
                />
                <button
                  type="button"
                  onClick={() => setShowPass(v => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300 transition-colors"
                >
                  {showPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {fieldErr('password') && (
                <p className="mt-1 text-2xs text-red-400">{fieldErr('password')}</p>
              )}
            </div>

            {/* Submit */}
            <button
              type="submit"
              disabled={loading}
              className={clsx(
                'btn-primary w-full justify-center',
                loading && 'pointer-events-none opacity-70'
              )}
            >
              {loading ? (
                <>
                  <span className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                  Signing in…
                </>
              ) : (
                <>
                  Sign in
                  <ArrowRight className="h-3.5 w-3.5" />
                </>
              )}
            </button>
          </form>
        </div>

        {/* Demo credentials */}
        <div className="mt-4 rounded-lg border border-white/8 bg-navy-900/60 p-4">
          <p className="mb-2.5 text-2xs font-medium text-muted uppercase tracking-wider">Demo credentials</p>
          <div className="space-y-1.5">
            {[
              { user: 'admin',   pass: 'admin123',   role: 'admin'   },
              { user: 'analyst', pass: 'analyst123', role: 'analyst' },
              { user: 'auditor', pass: 'auditor123', role: 'auditor' },
            ].map(({ user, pass, role }) => (
              <button
                key={user}
                type="button"
                onClick={() => setForm({ username: user, password: pass })}
                className="group flex w-full items-center justify-between rounded-md px-2.5 py-1.5 text-left transition-colors hover:bg-white/5"
              >
                <span className="font-mono text-xs text-slate-300 group-hover:text-white">
                  {user} / {pass}
                </span>
                <span className="font-mono text-2xs text-muted">{role}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Footer */}
        <p className="mt-4 text-center text-xs text-muted">
          Tax360 — Academic prototype · Not for production use
          <br />
          <span className="font-mono">v0.1.0-prototype</span>
        </p>
      </div>
    </div>
  )
}
