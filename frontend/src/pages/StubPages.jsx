import { useNavigate } from 'react-router-dom'
import { Lock, Home } from 'lucide-react'

// ── 404 Not Found ─────────────────────────────────────────────
export function NotFoundPage() {
  const navigate = useNavigate()
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-navy-950 text-center px-4">
      <p className="font-mono text-5xl font-medium text-moss-500 opacity-40">404</p>
      <h1 className="mt-3 font-display text-2xl text-slate-200">Page not found</h1>
      <p className="mt-2 text-sm text-secondary">The route you requested doesn't exist.</p>
      <button
        onClick={() => navigate('/dashboard')}
        className="btn-primary mt-6"
      >
        <Home className="h-4 w-4" />
        Back to dashboard
      </button>
    </div>
  )
}

// ── Unauthorized ──────────────────────────────────────────────
export function UnauthorizedPage() {
  const navigate = useNavigate()
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-navy-950 text-center px-4">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-red-950/40 border border-red-700/30">
        <Lock className="h-5 w-5 text-red-400" />
      </div>
      <h1 className="font-display text-2xl text-slate-200">Access denied</h1>
      <p className="mt-2 text-sm text-secondary">
        Your role doesn't have permission to view this page.
      </p>
      <button
        onClick={() => navigate('/dashboard')}
        className="btn-secondary mt-6"
      >
        <Home className="h-4 w-4" />
        Back to dashboard
      </button>
    </div>
  )
}
