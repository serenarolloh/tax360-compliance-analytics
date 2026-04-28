import { useState } from 'react'
import { PageShell } from '../components/layout/PageShell'
import { StatCard } from '../components/ui/StatCard'
import { ScoreHistoryChart, RiskDistributionBar } from '../components/ui/MiniChart'
import { Skeleton } from '../components/ui/primitives'
import {
  useAnalyticsSummary, useAnalyticsTrends,
  useSectorBreakdown, useComplianceSummary, useTurnoverBreakdown,
} from '../hooks/useQueries'
import { TrendingUp, Users, ShieldAlert, BarChart3 } from 'lucide-react'
import clsx from 'clsx'

const PERIODS = [
  { label: '30d', value: '30d' },
  { label: '90d', value: '90d' },
  { label: '1y',  value: '1y'  },
]

const BAND_COLORS = {
  critical: 'text-risk-critical',
  high:     'text-risk-high',
  medium:   'text-risk-medium',
  low:      'text-risk-low',
  none:     'text-muted',
}

function scoreColor(v) {
  if (v >= 0.65) return '#e03b3b'
  if (v >= 0.50) return '#e07c3b'
  if (v >= 0.40) return '#d4a017'
  return '#5a8a3c'
}

// Horizontal bar row used for sector / turnover / compliance breakdowns
function HBar({ label, value, maxValue, rightLabel, sub, color }) {
  const pct = maxValue > 0 ? Math.min(100, (value / maxValue) * 100) : 0
  return (
    <div>
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className="truncate text-xs text-secondary" title={label}>{label}</span>
        <div className="flex shrink-0 items-center gap-2.5">
          {sub && <span className="text-2xs text-muted">{sub}</span>}
          <span className="font-mono text-xs text-slate-300">{rightLabel}</span>
        </div>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.05]">
        <div
          className="h-full rounded-full transition-all duration-700"
          style={{ width: `${pct}%`, background: color || '#5a8a3c' }}
        />
      </div>
    </div>
  )
}

function ChartCard({ title, children, action, className }) {
  return (
    <div className={clsx('card space-y-4', className)}>
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-slate-200">{title}</h3>
        {action && <div>{action}</div>}
      </div>
      {children}
    </div>
  )
}

function BarSkeleton({ rows = 6 }) {
  return (
    <div className="space-y-3">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i}>
          <Skeleton className="mb-1 h-3 w-28" />
          <Skeleton className="h-1.5 w-full" />
        </div>
      ))}
    </div>
  )
}

export default function AnalyticsPage() {
  const [period, setPeriod] = useState('30d')

  const { data: summary,   isLoading: loadSum    } = useAnalyticsSummary()
  const { data: trends,    isLoading: loadTrend  } = useAnalyticsTrends(period)
  const { data: sectors,   isLoading: loadSector } = useSectorBreakdown()
  const { data: turnover,  isLoading: loadTurn   } = useTurnoverBreakdown()
  const { data: compFlags, isLoading: loadComp   } = useComplianceSummary()

  const dist  = summary?.risk_distribution ?? {}
  const total = Object.values(dist).reduce((s, v) => s + v, 0) || 1

  const trendData = (trends ?? []).map(d => ({ date: d.date, score: d.avg_score }))

  // Aggregate compliance flags: sum counts per category
  const catMap = {}
  ;(compFlags ?? []).forEach(r => {
    if (!catMap[r.category]) catMap[r.category] = { category: r.category, count: 0, max_impact: 0 }
    catMap[r.category].count     += r.count
    catMap[r.category].max_impact = Math.max(catMap[r.category].max_impact, r.avg_impact)
  })
  const compCats   = Object.values(catMap).sort((a, b) => b.count - a.count)
  const maxComp    = Math.max(...compCats.map(c => c.count), 1)
  const maxSector  = Math.max(...(sectors ?? []).map(s => s.avg_score), 0.01)
  const maxTurnover = Math.max(...(turnover ?? []).map(t => t.avg_score), 0.01)

  const trendAvg = trendData.length
    ? (trendData.reduce((s, d) => s + d.score, 0) / trendData.length * 100).toFixed(1)
    : null

  return (
    <PageShell
      title="Analytics"
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Analytics' }]}
    >
      {/* ── KPI cards ─────────────────────────────────────────── */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="Total Taxpayers"
          value={loadSum ? null : summary?.total_taxpayers?.toLocaleString() ?? '—'}
          icon={<Users />}
          accent="blue"
          loading={loadSum}
        />
        <StatCard
          label="Flagged (High+)"
          value={loadSum ? null : summary?.flagged_count?.toLocaleString() ?? '—'}
          subtext={loadSum ? null : `${((summary?.flagged_count ?? 0) / (summary?.total_taxpayers || 1) * 100).toFixed(1)}% of portfolio`}
          icon={<ShieldAlert />}
          accent="red"
          loading={loadSum}
        />
        <StatCard
          label="Compliance Rate"
          value={loadSum ? null : `${((summary?.compliance_rate ?? 0) * 100).toFixed(1)}%`}
          icon={<BarChart3 />}
          accent="green"
          loading={loadSum}
        />
        <StatCard
          label="Avg Risk Score"
          value={loadSum ? null : `${((summary?.avg_risk_score ?? 0) * 100).toFixed(1)}%`}
          icon={<TrendingUp />}
          accent="amber"
          loading={loadSum}
        />
      </div>

      {/* ── Trend + Distribution ──────────────────────────────── */}
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Trend chart — 2/3 width */}
        <ChartCard
          title="Average ML Risk Score Over Time"
          className="lg:col-span-2"
          action={
            <div className="flex gap-1">
              {PERIODS.map(p => (
                <button
                  key={p.value}
                  onClick={() => setPeriod(p.value)}
                  className={clsx(
                    'rounded px-2.5 py-1 font-mono text-2xs transition-colors',
                    period === p.value
                      ? 'border border-moss-600/40 bg-moss-600/20 text-moss-400'
                      : 'text-muted hover:text-secondary'
                  )}
                >
                  {p.label}
                </button>
              ))}
            </div>
          }
        >
          {loadTrend ? (
            <Skeleton className="h-24 w-full" />
          ) : trendData.length > 1 ? (
            <>
              <ScoreHistoryChart data={trendData} height={96} />
              <p className="text-right font-mono text-2xs text-muted">
                {trendData.length} data points · period avg {trendAvg}%
              </p>
            </>
          ) : (
            <div className="flex h-24 items-center justify-center">
              <p className="text-sm text-muted">No trend data for this period</p>
            </div>
          )}
        </ChartCard>

        {/* Risk Distribution */}
        <ChartCard title="Risk Band Distribution">
          {loadSum ? (
            <Skeleton className="h-24 w-full" />
          ) : (
            <>
              <RiskDistributionBar counts={dist} total={total} />
              <div className="mt-3 grid grid-cols-3 gap-y-3">
                {[
                  { key: 'critical', label: 'Critical' },
                  { key: 'high',     label: 'High'     },
                  { key: 'medium',   label: 'Medium'   },
                  { key: 'low',      label: 'Low'      },
                  { key: 'none',     label: 'None'     },
                ].map(b => (
                  <div key={b.key}>
                    <div className={clsx('font-mono text-base font-medium', BAND_COLORS[b.key])}>
                      {dist[b.key] ?? 0}
                    </div>
                    <div className="text-2xs text-muted">{b.label}</div>
                  </div>
                ))}
              </div>
            </>
          )}
        </ChartCard>
      </div>

      {/* ── Sector + Compliance ───────────────────────────────── */}
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <ChartCard title="Risk by Sector">
          {loadSector ? <BarSkeleton /> : (
            <div className="space-y-3">
              {(sectors ?? []).slice(0, 12).map(s => (
                <HBar
                  key={s.sector}
                  label={s.sector}
                  value={s.avg_score}
                  maxValue={maxSector}
                  rightLabel={`${(s.avg_score * 100).toFixed(1)}%`}
                  sub={`${s.count} firms`}
                  color={scoreColor(s.avg_score)}
                />
              ))}
            </div>
          )}
        </ChartCard>

        <ChartCard title="Compliance Flags by Category">
          {loadComp ? <BarSkeleton /> : compCats.length > 0 ? (
            <div className="space-y-3">
              {compCats.slice(0, 12).map(c => (
                <HBar
                  key={c.category}
                  label={c.category.replace(/_/g, ' ')}
                  value={c.count}
                  maxValue={maxComp}
                  rightLabel={c.count.toLocaleString()}
                  sub={`impact ${(c.max_impact * 100).toFixed(0)}%`}
                  color="#5a8a3c"
                />
              ))}
            </div>
          ) : (
            <div className="flex h-32 items-center justify-center">
              <p className="text-sm text-muted">No compliance data</p>
            </div>
          )}
        </ChartCard>
      </div>

      {/* ── Turnover Breakdown ────────────────────────────────── */}
      <div className="mt-4">
        <ChartCard title="Risk by Turnover Band">
          {loadTurn ? (
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-20 w-full" />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {(turnover ?? []).map(t => {
                const pct = (t.avg_score * 100).toFixed(1)
                const color = scoreColor(t.avg_score)
                return (
                  <div
                    key={t.turnover_band}
                    className="rounded-lg border border-white/8 bg-white/[0.03] p-4"
                  >
                    <div className="text-xs text-muted">{t.turnover_band}</div>
                    <div className="mt-1.5 font-mono text-2xl font-medium" style={{ color }}>
                      {pct}%
                    </div>
                    <div className="mt-1 text-2xs text-muted">avg risk · {t.count} firms</div>
                    <div className="mt-3 h-1 w-full overflow-hidden rounded-full bg-white/[0.05]">
                      <div
                        className="h-full rounded-full"
                        style={{ width: `${(t.avg_score / maxTurnover) * 100}%`, background: color }}
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </ChartCard>
      </div>
    </PageShell>
  )
}
