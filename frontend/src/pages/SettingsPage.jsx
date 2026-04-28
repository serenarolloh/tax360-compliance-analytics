import { useState } from 'react'
import { PageShell } from '../components/layout/PageShell'
import { Button, Spinner, Badge } from '../components/ui/primitives'
import { useAuth } from '../lib/auth'
import { useSystemHealth, useAdminRescore, useAdminBackfill, useAdminSeed } from '../hooks/useQueries'
import {
  User, Shield, Database, Activity, RefreshCw,
  CheckCircle, XCircle, AlertTriangle, ChevronRight,
  Lock, Layers, Cpu,
} from 'lucide-react'
import clsx from 'clsx'

// ── Utility: role badge styles ────────────────────────────────
const ROLE_STYLES = {
  admin:    'bg-moss-600/20 text-moss-400 border-moss-600/40',
  analyst:  'bg-blue-600/20 text-blue-400 border-blue-600/40',
  auditor:  'bg-amber-600/20 text-amber-400 border-amber-600/40',
  readonly: 'bg-slate-600/20 text-slate-400 border-slate-600/40',
}

function SectionCard({ title, icon: Icon, children, className }) {
  return (
    <div className={clsx('card space-y-4', className)}>
      <div className="flex items-center gap-2.5 border-b border-white/8 pb-3">
        <Icon className="h-4 w-4 text-muted" />
        <h3 className="text-sm font-medium text-slate-200">{title}</h3>
      </div>
      {children}
    </div>
  )
}

function Row({ label, children }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-xs text-secondary">{label}</span>
      <span className="text-right text-xs text-slate-300">{children}</span>
    </div>
  )
}

function StatusDot({ ok, label }) {
  return (
    <div className="flex items-center gap-2">
      {ok
        ? <CheckCircle className="h-3.5 w-3.5 text-moss-400" />
        : <XCircle    className="h-3.5 w-3.5 text-red-400"  />
      }
      <span className={clsx('text-xs', ok ? 'text-moss-400' : 'text-red-400')}>{label}</span>
    </div>
  )
}

// ── Password change form (demo only) ─────────────────────────
function PasswordForm() {
  const [form,    setForm]    = useState({ current: '', next: '', confirm: '' })
  const [status,  setStatus]  = useState('idle')  // idle | success | error
  const [errMsg,  setErrMsg]  = useState('')

  function handleSubmit(e) {
    e.preventDefault()
    setErrMsg('')
    if (!form.current) { setErrMsg('Enter your current password.'); return }
    if (form.next.length < 6) { setErrMsg('New password must be at least 6 characters.'); return }
    if (form.next !== form.confirm) { setErrMsg('Passwords do not match.'); return }
    setStatus('success')
    setForm({ current: '', next: '', confirm: '' })
    setTimeout(() => setStatus('idle'), 4000)
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      {status === 'success' && (
        <div className="flex items-center gap-2 rounded-md border border-moss-600/30 bg-moss-900/20 px-3 py-2 text-xs text-moss-400">
          <CheckCircle className="h-3.5 w-3.5" />
          Password updated successfully. (Demo mode — change not persisted.)
        </div>
      )}
      {errMsg && (
        <div className="flex items-center gap-2 rounded-md border border-red-700/30 bg-red-950/20 px-3 py-2 text-xs text-red-400">
          <AlertTriangle className="h-3.5 w-3.5" />
          {errMsg}
        </div>
      )}
      {[
        { key: 'current', label: 'Current password',  ph: '••••••••' },
        { key: 'next',    label: 'New password',       ph: 'Min 6 characters' },
        { key: 'confirm', label: 'Confirm new password', ph: 'Repeat new password' },
      ].map(({ key, label, ph }) => (
        <div key={key}>
          <label className="mb-1 block text-2xs text-muted">{label}</label>
          <input
            type="password"
            value={form[key]}
            onChange={e => setForm(f => ({ ...f, [key]: e.target.value }))}
            placeholder={ph}
            className="input-base"
          />
        </div>
      ))}
      <Button type="submit" variant="secondary" size="sm">
        <Lock className="h-3.5 w-3.5" />
        Update Password
      </Button>
    </form>
  )
}

// ── Admin data management ─────────────────────────────────────
function AdminControls() {
  const [token,   setToken]   = useState('dev-admin-token')
  const [results, setResults] = useState({})

  const rescore  = useAdminRescore(token)
  const backfill = useAdminBackfill(token)
  const seed     = useAdminSeed(token)

  async function run(key, mutation, opts) {
    setResults(r => ({ ...r, [key]: { status: 'loading' } }))
    try {
      const data = opts ? await mutation.mutateAsync(opts) : await mutation.mutateAsync()
      setResults(r => ({ ...r, [key]: { status: 'ok', data } }))
    } catch (e) {
      setResults(r => ({ ...r, [key]: { status: 'error', msg: e.response?.data?.detail || e.message } }))
    }
  }

  const ops = [
    {
      key:     'rescore',
      label:   'Re-score All Taxpayers',
      desc:    'Run the Isolation Forest + rule engine over all 1,000 taxpayers and write new risk scores.',
      icon:    Cpu,
      action:  () => run('rescore', rescore),
      variant: 'primary',
    },
    {
      key:     'backfill',
      label:   'Backfill Score History',
      desc:    'Generate 11 months of synthetic historical score rows per taxpayer, clearing old history.',
      icon:    Layers,
      action:  () => run('backfill', backfill),
      variant: 'secondary',
    },
    {
      key:     'seed',
      label:   'Re-seed from CSVs',
      desc:    'Reload taxpayer data from CSV files, re-run feature engineering, scoring, and compliance.',
      icon:    Database,
      action:  () => run('seed', seed),
      variant: 'secondary',
    },
  ]

  return (
    <div className="space-y-4">
      {/* Admin token input */}
      <div>
        <label className="mb-1 block text-2xs text-muted">Admin token</label>
        <input
          type="password"
          value={token}
          onChange={e => setToken(e.target.value)}
          className="input-base font-mono text-xs"
          placeholder="TAX360_ADMIN_TOKEN"
        />
      </div>

      {/* Operations */}
      <div className="space-y-3">
        {ops.map(op => {
          const res = results[op.key]
          const Icon = op.icon
          return (
            <div key={op.key} className="rounded-lg border border-white/8 p-3">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-2.5">
                  <Icon className="mt-0.5 h-4 w-4 text-muted shrink-0" />
                  <div>
                    <div className="text-xs font-medium text-slate-300">{op.label}</div>
                    <div className="mt-0.5 text-2xs text-muted">{op.desc}</div>
                  </div>
                </div>
                <Button
                  variant={op.variant}
                  size="sm"
                  disabled={res?.status === 'loading'}
                  onClick={op.action}
                  className="shrink-0"
                >
                  {res?.status === 'loading'
                    ? <><Spinner size="sm" />Running…</>
                    : <><RefreshCw className="h-3.5 w-3.5" />Run</>
                  }
                </Button>
              </div>
              {res && res.status !== 'loading' && (
                <div className={clsx(
                  'mt-2 rounded px-2.5 py-1.5 text-2xs font-mono',
                  res.status === 'ok'
                    ? 'bg-moss-900/20 text-moss-400'
                    : 'bg-red-950/20 text-red-400'
                )}>
                  {res.status === 'ok'
                    ? `✓ ${JSON.stringify(res.data).slice(0, 120)}`
                    : `✗ ${res.msg}`
                  }
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

// ── Page ──────────────────────────────────────────────────────
export default function SettingsPage() {
  const { user } = useAuth()
  const { data: health, isLoading: loadHealth } = useSystemHealth()

  const role       = user?.role ?? 'readonly'
  const roleStyle  = ROLE_STYLES[role] ?? ROLE_STYLES.readonly
  const initials   = (user?.name ?? 'U').split(' ').map(w => w[0]).join('').toUpperCase().slice(0, 2)

  return (
    <PageShell
      title="Settings"
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Settings' }]}
    >
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">

        {/* ── Left column ─────────────────────────────────────── */}
        <div className="space-y-4 lg:col-span-1">

          {/* Profile */}
          <SectionCard title="Your Profile" icon={User}>
            <div className="flex items-center gap-4">
              <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl bg-moss-600/15 border border-moss-600/25">
                <span className="font-display text-xl text-moss-400">{initials}</span>
              </div>
              <div className="min-w-0">
                <div className="truncate text-sm font-medium text-slate-200">{user?.name ?? '—'}</div>
                <div className="mt-0.5 truncate text-xs text-muted">{user?.email ?? '—'}</div>
                <div className="mt-1.5">
                  <span className={clsx('rounded border px-2 py-0.5 font-mono text-2xs', roleStyle)}>
                    {role}
                  </span>
                </div>
              </div>
            </div>

            <div className="space-y-2 border-t border-white/8 pt-3">
              <Row label="Username">{user?.username ?? '—'}</Row>
              <Row label="Session">Bearer JWT · 8 h expiry</Row>
            </div>
          </SectionCard>

          {/* Password */}
          <SectionCard title="Change Password" icon={Lock}>
            <PasswordForm />
          </SectionCard>

        </div>

        {/* ── Right column ────────────────────────────────────── */}
        <div className="space-y-4 lg:col-span-2">

          {/* System health */}
          <SectionCard title="System Health" icon={Activity}>
            {loadHealth ? (
              <div className="flex items-center gap-2 text-xs text-muted">
                <Spinner size="sm" /> Checking…
              </div>
            ) : health ? (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <StatusDot ok={health.db_connected}  label={health.db_connected ? 'Database connected' : 'Database offline'} />
                  <StatusDot ok={health.model_loaded}  label={health.model_loaded ? 'ML model loaded'    : 'ML model missing'}  />
                  <StatusDot ok={health.scaler_loaded} label={health.scaler_loaded ? 'Scaler loaded'      : 'Scaler missing'}    />
                  <StatusDot ok={health.policy_loaded} label={health.policy_loaded ? 'Policy loaded'      : 'Policy missing'}    />
                </div>
                <Row label="Feature rows">{(health.features_rows ?? 0).toLocaleString()}</Row>
              </div>
            ) : (
              <div className="text-xs text-red-400">Health endpoint unreachable</div>
            )}
          </SectionCard>

          {/* Model info */}
          <SectionCard title="Model & Scoring" icon={Cpu}>
            <div className="space-y-2">
              <Row label="Algorithm">Isolation Forest</Row>
              <Row label="Model version">1.0</Row>
              <Row label="Features">19 z-scaled features</Row>
              <Row label="Contamination">35%</Row>
              <Row label="Sigmoid scale">4.0 (sharpened)</Row>
              <Row label="Band thresholds">Percentile-calibrated</Row>
              <Row label="Rule engine">13 rules · 0.6 ML / 0.4 rule blend</Row>
            </div>
          </SectionCard>

          {/* Platform info */}
          <SectionCard title="Platform" icon={Shield}>
            <div className="space-y-2">
              <Row label="Version">v0.1.0-prototype</Row>
              <Row label="Environment">Development</Row>
              <Row label="Auth">JWT (HS256 · 8 h)</Row>
              <Row label="API">FastAPI 0.103 · Python 3.x</Row>
              <Row label="Frontend">React 18 · Vite · Tailwind CSS</Row>
              <Row label="Database">PostgreSQL (SQLAlchemy ORM)</Row>
            </div>
            <div className="mt-1 rounded-md border border-amber-700/25 bg-amber-950/15 px-3 py-2 text-2xs text-amber-400">
              Academic prototype — not for production use. Credentials are hardcoded for demo purposes.
            </div>
          </SectionCard>

          {/* Admin controls */}
          {role === 'admin' && (
            <SectionCard title="Data Management" icon={Database}>
              <AdminControls />
            </SectionCard>
          )}

        </div>
      </div>
    </PageShell>
  )
}
