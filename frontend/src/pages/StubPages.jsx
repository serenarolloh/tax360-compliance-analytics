import { useNavigate } from 'react-router-dom'
import { PageShell } from '../components/layout/PageShell'
import { EmptyState } from '../components/ui/primitives'
import {
  Users, AlertTriangle, ShieldCheck,
  BarChart3, FileText, Settings,
  Lock, Home,
} from 'lucide-react'

// ── Generic stub factory ──────────────────────────────────────
function StubPage({ title, icon: Icon, description, breadcrumbs }) {
  return (
    <PageShell title={title} breadcrumbs={breadcrumbs}>
      <div className="flex h-full min-h-[400px] items-center justify-center">
        <EmptyState
          icon={<Icon />}
          title={title}
          description={description || 'This section is coming in Phase 2. The backend endpoints are ready.'}
        />
      </div>
    </PageShell>
  )
}

// ── Exported stub pages ───────────────────────────────────────
export function TaxpayersPage() {
  return (
    <StubPage
      title="Taxpayers"
      icon={Users}
      description="Browse, search, and drill into individual taxpayer profiles. Coming in Phase 2."
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Taxpayers' }]}
    />
  )
}

export function RiskPage() {
  return (
    <StubPage
      title="Risk Scores"
      icon={AlertTriangle}
      description="Full risk score explorer with Isolation Forest outputs and score distributions. Coming in Phase 2."
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Risk Scores' }]}
    />
  )
}

export function CompliancePage() {
  return (
    <StubPage
      title="Compliance"
      icon={ShieldCheck}
      description="Rule-based compliance evaluation results, violation catalog, and anomaly flags. Coming in Phase 2."
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Compliance' }]}
    />
  )
}

export function AnalyticsPage() {
  return (
    <StubPage
      title="Analytics"
      icon={BarChart3}
      description="Cohort analysis, sector breakdowns, and trend charts. Coming in Phase 3."
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Analytics' }]}
    />
  )
}

export function ReportsPage() {
  return (
    <StubPage
      title="Reports"
      icon={FileText}
      description="Generate and export compliance reports for auditors. Coming in Phase 3."
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Reports' }]}
    />
  )
}

export function SettingsPage() {
  return (
    <StubPage
      title="Settings"
      icon={Settings}
      description="Platform configuration, user management, and audit log. Coming in Phase 4."
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Settings' }]}
    />
  )
}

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