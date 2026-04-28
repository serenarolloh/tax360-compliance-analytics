import { useNavigate } from 'react-router-dom'
import {
  Users, AlertTriangle, ShieldCheck, TrendingUp,
  RefreshCw, MapPin, DollarSign, Activity,
} from 'lucide-react'
import {
  PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend,
} from 'recharts'
import clsx from 'clsx'
import { PageShell }  from '../components/layout/PageShell'
import { RiskPill, RiskBar, scoreToLevel } from '../components/ui/RiskPill'
import { DataTable }  from '../components/ui/DataTable'
import { Badge, Button, Skeleton } from '../components/ui/primitives'
import { useAnalyticsSummary, useTopRisk, useRiskMap } from '../hooks/useQueries'
import { useI18n } from '../lib/i18n'

// ── Heat Card ─────────────────────────────────────────────────
function HeatCard({ label, value, subtext, icon: Icon, gradient, loading }) {
  return (
    <div className={clsx(
      'relative overflow-hidden rounded-xl border border-white/10 p-5',
      gradient
    )}>
      <div className="pointer-events-none absolute inset-0 opacity-[0.06]">
        <svg className="h-full w-full"><defs><pattern id={`hgrid-${label}`} width="16" height="16" patternUnits="userSpaceOnUse"><path d="M16 0L0 0 0 16" fill="none" stroke="white" strokeWidth="0.5"/></pattern></defs><rect width="100%" height="100%" fill={`url(#hgrid-${label})`}/></svg>
      </div>
      <div className="relative">
        <div className="mb-3 flex items-start justify-between">
          <p className="text-xs font-medium text-white/70 uppercase tracking-wider">{label}</p>
          {Icon && <Icon className="h-4 w-4 text-white/40" />}
        </div>
        {loading
          ? <div className="h-8 w-28 animate-pulse rounded bg-white/10" />
          : <p className="font-mono text-2xl font-bold text-white leading-none">{value ?? '—'}</p>
        }
        {subtext && <p className="mt-1.5 text-xs text-white/55">{subtext}</p>}
      </div>
    </div>
  )
}

// ── Risk Doughnut ─────────────────────────────────────────────
const DONUT_COLORS = {
  critical: '#e03b3b',
  high:     '#e07c3b',
  medium:   '#d4a017',
  low:      '#5a8a3c',
  none:     '#374151',
}

const CustomTooltip = ({ active, payload }) => {
  if (!active || !payload?.length) return null
  const d = payload[0]
  return (
    <div className="rounded-lg border border-white/10 bg-navy-800 px-3 py-2 shadow-lg">
      <p className="text-xs font-medium text-slate-200">{d.name}</p>
      <p className="font-mono text-sm" style={{ color: d.payload.fill }}>
        {d.value.toLocaleString()} <span className="text-muted text-xs">({((d.value / d.payload.total) * 100).toFixed(1)}%)</span>
      </p>
    </div>
  )
}

function RiskDonut({ distribution, loading }) {
  if (loading) return <div className="flex h-48 items-center justify-center"><div className="h-32 w-32 animate-pulse rounded-full bg-white/5" /></div>

  const total = Object.values(distribution).reduce((s, v) => s + v, 0) || 1
  const data = [
    { name: 'Critical', key: 'critical' },
    { name: 'High',     key: 'high'     },
    { name: 'Medium',   key: 'medium'   },
    { name: 'Low',      key: 'low'      },
    { name: 'None',     key: 'none'     },
  ]
    .map(d => ({ ...d, value: distribution[d.key] ?? 0, fill: DONUT_COLORS[d.key], total }))
    .filter(d => d.value > 0)

  const flagged = (distribution.critical ?? 0) + (distribution.high ?? 0)

  return (
    <div className="relative">
      <ResponsiveContainer width="100%" height={200}>
        <PieChart>
          <Pie
            data={data}
            cx="50%"
            cy="50%"
            innerRadius={58}
            outerRadius={88}
            paddingAngle={2}
            dataKey="value"
            stroke="none"
          >
            {data.map((entry, i) => (
              <Cell key={i} fill={entry.fill} />
            ))}
          </Pie>
          <Tooltip content={<CustomTooltip />} />
        </PieChart>
      </ResponsiveContainer>
      {/* Center label */}
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-mono text-xl font-bold text-slate-100">{flagged}</span>
        <span className="text-2xs text-muted">flagged</span>
      </div>
      {/* Legend */}
      <div className="mt-1 grid grid-cols-3 gap-x-3 gap-y-1 px-2">
        {data.map(d => (
          <div key={d.key} className="flex items-center gap-1">
            <span className="h-1.5 w-1.5 flex-shrink-0 rounded-full" style={{ background: d.fill }} />
            <span className="truncate font-mono text-2xs text-muted">{d.name}</span>
            <span className="ml-auto font-mono text-2xs text-secondary">{d.value}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

// ── Global Risk Map ───────────────────────────────────────────
function cellStyle(score) {
  if (score >= 0.65) return 'bg-red-700/60 text-red-200 border-red-600/40'
  if (score >= 0.50) return 'bg-orange-700/60 text-orange-200 border-orange-600/40'
  if (score >= 0.40) return 'bg-yellow-700/50 text-yellow-200 border-yellow-600/40'
  if (score > 0)     return 'bg-moss-800/50 text-moss-200 border-moss-700/40'
  return 'bg-white/[0.02] text-slate-600 border-white/5'
}

function GlobalRiskMap({ data, loading }) {
  if (loading) return <div className="space-y-1.5">{Array.from({length:4}).map((_,i) => <Skeleton key={i} className="h-7 w-full" />)}</div>
  const cells = data ?? []
  if (!cells.length) return <p className="py-6 text-center text-xs text-muted">No risk map data</p>

  const sectors = [...new Set(cells.map(c => c.sector))].sort()
  const regionTotals = {}
  cells.forEach(c => { regionTotals[c.region] = (regionTotals[c.region] || 0) + c.count })
  const regions = Object.entries(regionTotals).sort((a,b)=>b[1]-a[1]).slice(0,7).map(([r])=>r)
  const lookup = {}
  cells.forEach(c => { lookup[`${c.sector}::${c.region}`] = c })

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-0.5 text-2xs">
        <thead>
          <tr>
            <th className="py-1 pr-2 text-left font-medium text-muted w-24">Sector ↓ / Region →</th>
            {regions.map(r => <th key={r} className="px-1 py-1 text-center font-medium text-muted whitespace-nowrap">{r.slice(0,7)}</th>)}
          </tr>
        </thead>
        <tbody>
          {sectors.map(sector => (
            <tr key={sector}>
              <td className="py-0.5 pr-2 text-secondary font-medium truncate">{sector.slice(0,14)}</td>
              {regions.map(region => {
                const cell = lookup[`${sector}::${region}`]
                const score = cell?.avg_score ?? 0
                return (
                  <td key={region} className="px-0.5 py-0.5">
                    <div
                      className={clsx('rounded border px-1 py-1 text-center font-mono transition-all hover:scale-105 hover:z-10 cursor-default', cellStyle(score))}
                      title={cell ? `${sector} × ${region}: ${(score*100).toFixed(1)}% · ${cell.count} firms` : 'No data'}
                    >
                      {cell ? `${(score*100).toFixed(0)}` : '·'}
                    </div>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-2 flex flex-wrap gap-3 text-2xs text-muted">
        <span>Score % by sector × region:</span>
        {[['≥65 CRITICAL','bg-red-700/60'],['50–65 HIGH','bg-orange-700/60'],['40–50 MED','bg-yellow-700/50'],['<40 LOW','bg-moss-800/50']].map(([l,c])=>(
          <span key={l} className="flex items-center gap-1">
            <span className={`inline-block h-2.5 w-2.5 rounded ${c}`} />{l}
          </span>
        ))}
      </div>
    </div>
  )
}

// ── Risk Queue columns ────────────────────────────────────────
const QUEUE_COLS = [
  { key: 'rank',      label: '#',           width: 36,  align: 'center',
    render: (_, row, idx) => <span className="font-mono text-2xs text-muted">{(idx??0)+1}</span> },
  { key: 'id',        label: 'Taxpayer ID', width: 110, mono: true },
  { key: 'name',      label: 'Entity',      sortable: true },
  { key: 'sector',    label: 'Sector',      width: 110,
    render: v => <Badge variant="default">{v}</Badge> },
  { key: 'risk_score', label: 'CRS',        width: 160, sortable: true,
    render: v => (
      <div className="space-y-1 pr-2">
        <RiskPill level={scoreToLevel(v)} score={v} size="sm" />
        <RiskBar score={v} />
      </div>
    )},
  { key: 'violations', label: 'Flags', width: 60, align: 'center', sortable: true,
    render: v => v > 0
      ? <span className="font-mono text-xs text-red-400 font-medium">{v}</span>
      : <span className="font-mono text-xs text-muted">—</span>,
  },
  { key: 'risk_band', label: 'Action',   width: 130,
    render: v => {
      const band = (v||'').toUpperCase()
      if (band === 'CRITICAL') return <span className="rounded bg-red-900/40 border border-red-700/40 px-2 py-0.5 font-mono text-2xs text-red-300">Audit Referral</span>
      if (band === 'HIGH')     return <span className="rounded bg-orange-900/40 border border-orange-700/40 px-2 py-0.5 font-mono text-2xs text-orange-300">Desk Review</span>
      if (band === 'MEDIUM')   return <span className="rounded bg-yellow-900/30 border border-yellow-700/30 px-2 py-0.5 font-mono text-2xs text-yellow-300">Notification</span>
      return <span className="text-2xs text-muted">Monitor</span>
    },
  },
]

// ── Page ──────────────────────────────────────────────────────
export default function DashboardPage() {
  const navigate = useNavigate()
  const { t } = useI18n()

  const { data: summary,  isLoading: sumLoading,  refetch: refetchSummary } = useAnalyticsSummary()
  const { data: topRisk,  isLoading: riskLoading, refetch: refetchRisk   } = useTopRisk(50)
  const { data: riskMap,  isLoading: mapLoading,  refetch: refetchMap    } = useRiskMap()

  const dist = summary?.risk_distribution ?? {}
  const revAtRisk = summary?.revenue_at_risk ?? 0
  const revStr = revAtRisk >= 1e9
    ? `KSh ${(revAtRisk/1e9).toFixed(1)}B`
    : revAtRisk >= 1e6
      ? `KSh ${(revAtRisk/1e6).toFixed(1)}M`
      : `KSh ${Math.round(revAtRisk).toLocaleString()}`

  return (
    <PageShell
      title={t('triageCenter')}
      subtitle={t('triageSub')}
      actions={
        <Button size="sm" variant="secondary" onClick={() => { refetchSummary(); refetchRisk(); refetchMap() }}>
          <RefreshCw className="h-3.5 w-3.5" />
          {t('refresh')}
        </Button>
      }
    >
      {/* ── Heat Cards ────────────────────────────────────────── */}
      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <HeatCard
          label={t('revenueAtRisk')}
          value={revAtRisk > 0 ? revStr : '—'}
          subtext={t('criticalHighFlags')}
          icon={DollarSign}
          gradient="bg-gradient-to-br from-red-950/80 to-red-900/40"
          loading={sumLoading}
        />
        <HeatCard
          label={t('flaggedEntities')}
          value={summary?.flagged_count?.toLocaleString()}
          subtext={`${summary ? ((summary.flagged_count/summary.total_taxpayers)*100).toFixed(1) : '—'}% ${t('ofPortfolio')}`}
          icon={AlertTriangle}
          gradient="bg-gradient-to-br from-orange-950/70 to-orange-900/30"
          loading={sumLoading}
        />
        <HeatCard
          label={t('complianceRate')}
          value={summary ? `${(summary.compliance_rate*100).toFixed(1)}%` : null}
          subtext={t('filingCompliance')}
          icon={ShieldCheck}
          gradient="bg-gradient-to-br from-moss-950/70 to-moss-900/30"
          loading={sumLoading}
        />
        <HeatCard
          label={t('avgRiskScore')}
          value={summary ? `${(summary.avg_risk_score*100).toFixed(1)}` : null}
          subtext={t('compositeRiskScore')}
          icon={Activity}
          gradient="bg-gradient-to-br from-blue-950/70 to-blue-900/30"
          loading={sumLoading}
        />
      </div>

      {/* ── Doughnut + Risk Map ───────────────────────────────── */}
      <div className="mb-5 grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Doughnut */}
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-5">
          <div className="mb-2 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-medium text-slate-200">{t('populationRisk')}</h2>
              <p className="text-xs text-muted">{summary?.total_taxpayers?.toLocaleString()} {t('entitiesScored')}</p>
            </div>
            <Badge variant="accent">{t('live')}</Badge>
          </div>
          <RiskDonut distribution={dist} loading={sumLoading} />
        </div>

        {/* Risk Map — 2 cols */}
        <div className="lg:col-span-2 rounded-xl border border-white/5 bg-navy-900/60 p-5">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <div className="flex items-center gap-2">
                <MapPin className="h-4 w-4 text-moss-400" />
                <h2 className="text-sm font-medium text-slate-200">{t('globalRiskMap')}</h2>
              </div>
              <p className="mt-0.5 text-xs text-muted">{t('riskMapSub')}</p>
            </div>
            <Button size="sm" variant="ghost" onClick={() => navigate('/analytics')}>
              {t('fullAnalytics')} →
            </Button>
          </div>
          <GlobalRiskMap data={riskMap} loading={mapLoading} />
        </div>
      </div>

      {/* ── Ranked Risk Queue ─────────────────────────────────── */}
      <div className="rounded-xl border border-white/5 bg-navy-900/60">
        <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
          <div>
            <h2 className="text-sm font-medium text-slate-200">{t('rankedRiskQueue')}</h2>
            <p className="mt-0.5 text-xs text-muted">{t('rankedRiskQueueSub')}</p>
          </div>
          <div className="flex items-center gap-2">
            <Badge variant="warning">{t('live')}</Badge>
            <Button size="sm" variant="ghost" onClick={() => navigate('/taxpayers')}>
              {t('viewAll')} →
            </Button>
          </div>
        </div>
        <DataTable
          columns={QUEUE_COLS}
          data={topRisk ?? []}
          loading={riskLoading}
          pageSize={15}
          emptyMsg={t('noHighRisk')}
          onRowClick={row => navigate(`/taxpayers/${row.id}`)}
          rowKey="id"
        />
      </div>
    </PageShell>
  )
}
