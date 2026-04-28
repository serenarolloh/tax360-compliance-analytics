import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, ChevronRight, X, BarChart2 } from 'lucide-react'
import clsx from 'clsx'
import { PageShell }               from '../components/layout/PageShell'
import { StatCard } from '../components/ui/StatCard'
import { Badge, Button, Divider } from '../components/ui/primitives'
import { DataTable }               from '../components/ui/DataTable'
import { DonutGauge }              from '../components/ui/MiniChart'
import { useAnomalies } from '../hooks/useQueries'

const STATUS_VARIANT = {
  'New':          'danger',
  'Under Review': 'warning',
  'Escalated':    'info',
  'Closed':       'default',
}

const COLUMNS = [
  { key: 'id',             label: 'Flag ID',       width: 110, mono: true,
    render: v => <span className="font-mono text-xs text-slate-300">{v}</span> },
  { key: 'taxpayer_id',    label: 'Taxpayer ID',   width: 110, mono: true,
    render: v => <span className="font-mono text-xs">{v}</span> },
  { key: 'taxpayer_name',  label: 'Taxpayer',      sortable: true },
  { key: 'sector',         label: 'Sector',        width: 120,
    render: v => <Badge variant="default">{v ?? '—'}</Badge> },
  { key: 'anomaly_score',  label: 'Anomaly score', width: 120, align: 'right', sortable: true,
    render: v => (
      <span className={clsx(
        'font-mono text-xs font-medium',
        v >= 0.85 ? 'text-red-400' : v >= 0.7 ? 'text-orange-400' : 'text-yellow-400'
      )}>
        {(v * 100).toFixed(1)}
      </span>
    ),
  },
  { key: 'status',         label: 'Status',        width: 120,
    render: v => <Badge variant={STATUS_VARIANT[v] || 'default'}>{v}</Badge> },
  { key: 'assigned_to',    label: 'Assigned',      width: 120,
    render: v => v
      ? <span className="text-xs text-secondary">{v}</span>
      : <span className="text-muted text-xs">Unassigned</span>,
  },
  { key: 'flagged_date',   label: 'Flagged',       width: 110,
    render: v => <span className="font-mono text-xs text-secondary">{v ?? '—'}</span> },
]

export default function AnomalyFlagsPage() {
  const navigate    = useNavigate()
  const [selected, setSelected] = useState(null)
  const [statusFilt, setStatusFilt] = useState('all')

  const { data: anomalyData, isLoading } = useAnomalies(
    statusFilt !== 'all' ? { status: statusFilt } : {}
  )

  const flags = anomalyData?.items ?? []
  const total = anomalyData?.total ?? 0

  const flag = selected ? flags.find(f => f.id === selected) : null

  const newCount      = flags.filter(f => f.status === 'New').length
  const reviewCount   = flags.filter(f => f.status === 'Under Review').length
  const avgScore      = flags.length ? flags.reduce((s, f) => s + f.anomaly_score, 0) / flags.length : 0

  return (
    <PageShell
      title="Anomaly flags"
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Compliance', href: '/compliance' }, { label: 'Anomaly flags' }]}
    >
      {/* Stats */}
      <div className="stagger-children mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Total flags"       value={total}       loading={isLoading} />
        <StatCard label="New (unreviewed)"  value={newCount}    accent="red"   loading={isLoading} />
        <StatCard label="Under review"      value={reviewCount} accent="amber" loading={isLoading} />
        <StatCard label="Avg anomaly score" value={(avgScore * 100).toFixed(1)} accent="default" loading={isLoading} />
      </div>

      <div className={clsx('flex gap-5 transition-all', flag ? 'lg:flex-row' : 'flex-col')}>

        {/* Table column */}
        <div className={clsx('min-w-0', flag ? 'flex-1' : 'w-full')}>
          {/* Status filter */}
          <div className="mb-3 flex items-center gap-2">
            {['all', 'New', 'Under Review', 'Escalated', 'Closed'].map(s => (
              <button
                key={s}
                onClick={() => setStatusFilt(s)}
                className={clsx(
                  'rounded-full border px-3 py-1 text-xs transition-all duration-150',
                  statusFilt === s
                    ? 'border-moss-600/50 bg-moss-600/15 text-moss-300'
                    : 'border-white/8 text-secondary hover:text-slate-200'
                )}
              >
                {s === 'all' ? `All (${total})` : s}
              </button>
            ))}
          </div>

          <div className="rounded-xl border border-white/5 bg-navy-900/60">
            <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
              <div>
                <h2 className="text-sm font-medium text-slate-200">Isolation Forest flags</h2>
                <p className="mt-0.5 text-xs text-muted">
                  {flags.length} record{flags.length !== 1 ? 's' : ''} · Click a row for detail
                </p>
              </div>
              <Badge variant={newCount > 0 ? 'danger' : 'default'}>
                {newCount} new
              </Badge>
            </div>
            <DataTable
              columns={COLUMNS}
              data={flags}
              loading={isLoading}
              pageSize={10}
              rowKey="id"
              emptyMsg="No anomaly flags"
              onRowClick={row => setSelected(row.id === selected ? null : row.id)}
            />
          </div>
        </div>

        {/* Detail panel */}
        {flag && (
          <div className="w-full lg:w-80 flex-shrink-0 animate-slide-up">
            <div className="sticky top-20 rounded-xl border border-white/8 bg-navy-900/80 overflow-hidden">
              <div className="flex items-center justify-between border-b border-white/5 px-4 py-3">
                <span className="font-mono text-xs text-slate-300">{flag.id}</span>
                <button onClick={() => setSelected(null)} className="text-slate-500 hover:text-slate-200 transition-colors">
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="p-4 space-y-4">
                <div className="flex items-center gap-4">
                  <DonutGauge
                    value={flag.anomaly_score}
                    size={72}
                    label={(flag.anomaly_score * 100).toFixed(0)}
                    sublabel="anomaly"
                  />
                  <div className="space-y-1">
                    <p className="text-sm font-medium text-slate-200">{flag.taxpayer_name}</p>
                    <p className="font-mono text-xs text-muted">{flag.taxpayer_id}</p>
                    <Badge variant="default">{flag.sector}</Badge>
                  </div>
                </div>

                <Divider />

                <div className="space-y-2">
                  <div className="flex justify-between text-xs">
                    <span className="text-muted">Status</span>
                    <Badge variant={STATUS_VARIANT[flag.status]}>{flag.status}</Badge>
                  </div>
                  <div className="flex justify-between text-xs">
                    <span className="text-muted">Assigned to</span>
                    <span className="text-secondary">{flag.assigned_to || 'Unassigned'}</span>
                  </div>
                  <div className="flex justify-between text-xs">
                    <span className="text-muted">Flagged</span>
                    <span className="font-mono text-secondary">{flag.flagged_date}</span>
                  </div>
                </div>

                {flag.region && (
                  <div className="flex justify-between text-xs">
                    <span className="text-muted">Region</span>
                    <span className="font-mono text-secondary">{flag.region}</span>
                  </div>
                )}

                {flag.features?.length > 0 && (
                  <>
                    <Divider label="SHAP contributions" />
                    {flag.baseline_score != null && (
                      <div className="mb-2 flex items-center justify-between rounded border border-white/5 bg-navy-800/50 px-2.5 py-1.5">
                        <span className="text-2xs text-muted">Baseline population avg</span>
                        <span className="font-mono text-2xs text-slate-400">{(flag.baseline_score * 100).toFixed(1)}%</span>
                      </div>
                    )}
                    <div className="space-y-2">
                      {flag.features.map(f => {
                        const isRisk    = f.contribution > 0
                        const barWidth  = Math.min(100, Math.abs(f.contribution) * 500)
                        const dispName  = f.label || f.name
                        const valStr    = typeof f.value === 'number' ? f.value.toFixed(2) : (f.value ?? '—')
                        const contribPct = (f.contribution * 100).toFixed(1)
                        return (
                          <div key={f.key || f.name}>
                            <div className="mb-0.5 flex items-center justify-between gap-1">
                              <span className="truncate text-2xs text-muted max-w-[120px]" title={dispName}>{dispName}</span>
                              <div className="flex items-center gap-1 shrink-0">
                                <span className="font-mono text-2xs text-slate-500">{valStr}</span>
                                <span className={clsx('font-mono text-2xs font-medium', isRisk ? 'text-red-400' : 'text-moss-400')}>
                                  {isRisk ? '+' : ''}{contribPct}
                                </span>
                              </div>
                            </div>
                            <div className="flex h-1 w-full overflow-hidden rounded-full bg-navy-700">
                              <div
                                className={clsx('h-full rounded-full', isRisk ? 'bg-red-500/60' : 'bg-moss-500/60')}
                                style={{ width: `${barWidth}%` }}
                              />
                            </div>
                          </div>
                        )
                      })}
                    </div>
                    <div className="flex items-center justify-between rounded border border-white/5 bg-navy-800/50 px-2.5 py-1.5">
                      <span className="text-2xs text-muted">Final anomaly score</span>
                      <span className={clsx(
                        'font-mono text-2xs font-semibold',
                        flag.anomaly_score >= 0.85 ? 'text-red-400' :
                        flag.anomaly_score >= 0.70 ? 'text-orange-400' : 'text-yellow-400'
                      )}>{(flag.anomaly_score * 100).toFixed(1)}%</span>
                    </div>
                  </>
                )}

                <Divider />

                <div className="flex flex-col gap-2">
                  <Button
                    size="sm"
                    variant="primary"
                    className="w-full justify-center"
                    onClick={() => navigate(`/taxpayers/${flag.taxpayer_id}`)}
                  >
                    View full profile
                    <ChevronRight className="h-3.5 w-3.5" />
                  </Button>
                  <div className="grid grid-cols-2 gap-2">
                    <Button size="sm" variant="secondary" className="w-full justify-center text-xs">Assign</Button>
                    <Button size="sm" variant="secondary" className="w-full justify-center text-xs">Escalate</Button>
                  </div>
                  <Button size="sm" variant="ghost" className="w-full justify-center text-xs text-muted">
                    Mark closed
                  </Button>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </PageShell>
  )
}
