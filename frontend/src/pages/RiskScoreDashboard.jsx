import { useState, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import clsx from 'clsx'
import { PageShell }                from '../components/layout/PageShell'
import { RiskPill, RiskBar, scoreToLevel } from '../components/ui/RiskPill'
import { StatCard }   from '../components/ui/StatCard'
import { Badge, Button }  from '../components/ui/primitives'
import { DataTable }                from '../components/ui/DataTable'
import { RiskDistributionBar, MiniBarChart } from '../components/ui/MiniChart'
import { useTaxpayers, useRiskDistribution, useAnalyticsSummary } from '../hooks/useQueries'
import { analyticsApi } from '../lib/api'
import { useQuery } from '@tanstack/react-query'

const SCORE_BUCKETS = [
  { label: '0–20',  min: 0,   max: 0.2, color: '#374151' },
  { label: '21–40', min: 0.2, max: 0.4, color: '#5a8a3c' },
  { label: '41–60', min: 0.4, max: 0.6, color: '#d4a017' },
  { label: '61–80', min: 0.6, max: 0.8, color: '#e07c3b' },
  { label: '81–100',min: 0.8, max: 1.01,color: '#e03b3b' },
]

const COLUMNS = [
  { key: 'id',         label: 'ID',        width: 110, mono: true,
    render: v => <span className="font-mono text-xs text-slate-300">{v}</span> },
  { key: 'name',       label: 'Taxpayer',  sortable: true },
  { key: 'sector',     label: 'Sector',    width: 120,
    render: v => <Badge variant="default">{v ?? '—'}</Badge> },
  { key: 'risk_score', label: 'Score',     width: 170, sortable: true,
    render: v => (
      <div className="space-y-1 pr-2">
        <RiskPill level={scoreToLevel(v)} score={v} size="sm" />
        <RiskBar score={v} />
      </div>
    ),
  },
  { key: 'violations', label: 'Violations', width: 80, align: 'center', sortable: true,
    render: v => <span className={clsx('font-mono text-xs', v > 0 ? 'text-red-400' : 'text-muted')}>{v}</span> },
]

export default function RiskScoreDashboard() {
  const navigate = useNavigate()
  const [levelFilter, setLevelFilter] = useState('all')

  const { data: listData, isLoading: taxpayersLoading, refetch } = useTaxpayers({ limit: 500 })
  const { data: distrib,  isLoading: distribLoading }            = useRiskDistribution()
  const { data: sectorData } = useQuery({
    queryKey: ['sector-breakdown'],
    queryFn: analyticsApi.sectorBreak,
    staleTime: 1000 * 60 * 10,
  })

  const taxpayers = listData?.items ?? []
  const counts    = distrib?.counts ?? { critical: 0, high: 0, medium: 0, low: 0, none: 0 }
  const total     = distrib?.total  ?? 0

  const bucketData = SCORE_BUCKETS.map(b => ({
    ...b,
    value: taxpayers.filter(t => t.risk_score >= b.min && t.risk_score < b.max).length,
  }))

  const sectorRisk = useMemo(() => {
    if (sectorData?.length) {
      return sectorData
        .slice(0, 8)
        .map(s => ({ label: s.sector.slice(0, 4), value: s.avg_score, color: '#5a8a3c' }))
    }
    // derive from taxpayers if API not yet seeded
    const map = {}
    taxpayers.forEach(t => {
      if (!map[t.sector]) map[t.sector] = { sum: 0, n: 0 }
      map[t.sector].sum += t.risk_score
      map[t.sector].n++
    })
    return Object.entries(map)
      .map(([sector, { sum, n }]) => ({ label: sector.slice(0, 4), value: parseFloat((sum / n).toFixed(3)), color: '#5a8a3c' }))
      .sort((a, b) => b.value - a.value)
      .slice(0, 8)
  }, [taxpayers, sectorData])

  const filtered = useMemo(() => {
    if (levelFilter === 'all') return taxpayers
    return taxpayers.filter(t => scoreToLevel(t.risk_score) === levelFilter)
  }, [taxpayers, levelFilter])

  return (
    <PageShell
      title="Risk scores"
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Risk Scores' }]}
      actions={
        <Button size="sm" variant="secondary" onClick={() => refetch()}>
          <RefreshCw className="h-3.5 w-3.5" /> Re-score all
        </Button>
      }
    >
      {/* Summary row */}
      <div className="stagger-children mb-5 grid grid-cols-2 gap-3 lg:grid-cols-5">
        {[
          { label: 'Critical', count: counts.critical, accent: 'red',     level: 'critical' },
          { label: 'High',     count: counts.high,     accent: 'amber',   level: 'high' },
          { label: 'Medium',   count: counts.medium,   accent: 'default', level: 'medium' },
          { label: 'Low',      count: counts.low,      accent: 'green',   level: 'low' },
          { label: 'None',     count: counts.none,     accent: 'default', level: 'none' },
        ].map(b => (
          <div
            key={b.level}
            onClick={() => setLevelFilter(levelFilter === b.level ? 'all' : b.level)}
            className={clsx('cursor-pointer transition-all', levelFilter === b.level && 'ring-1 ring-moss-500/50 rounded-lg')}
          >
            <StatCard label={b.label} value={b.count} accent={b.accent} loading={distribLoading} />
          </div>
        ))}
      </div>

      {/* Charts row */}
      <div className="mb-5 grid gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-5">
          <h3 className="mb-1 text-sm font-medium text-slate-200">Risk distribution</h3>
          <p className="mb-4 text-xs text-muted">{total} taxpayers total</p>
          <RiskDistributionBar counts={counts} total={total} />
        </div>

        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-5">
          <h3 className="mb-1 text-sm font-medium text-slate-200">Score histogram</h3>
          <p className="mb-3 text-xs text-muted">Taxpayer count by score band</p>
          <MiniBarChart
            data={bucketData.map(b => ({ label: b.label, value: b.value, color: b.color }))}
            width={220}
            height={72}
          />
        </div>

        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-5">
          <h3 className="mb-1 text-sm font-medium text-slate-200">Avg score by sector</h3>
          <p className="mb-3 text-xs text-muted">Top 8 highest-risk sectors</p>
          <div className="space-y-1.5">
            {sectorRisk.map(s => (
              <div key={s.label} className="flex items-center gap-2">
                <span className="w-16 font-mono text-2xs text-muted truncate">{s.label}</span>
                <div className="h-1.5 flex-1 rounded-full bg-navy-700">
                  <div
                    className="h-full rounded-full"
                    style={{ width: `${(s.value * 100).toFixed(0)}%`, background: s.value >= 0.6 ? '#e07c3b' : '#5a8a3c' }}
                  />
                </div>
                <span className="font-mono text-2xs text-secondary w-8 text-right">{(s.value * 100).toFixed(0)}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Filter pills */}
      <div className="mb-3 flex items-center gap-2">
        <span className="text-xs text-muted">Filter:</span>
        {['all', 'critical', 'high', 'medium', 'low'].map(l => (
          <button
            key={l}
            onClick={() => setLevelFilter(l)}
            className={clsx(
              'rounded-full border px-3 py-1 text-xs font-medium transition-all duration-150',
              levelFilter === l
                ? 'border-moss-600/50 bg-moss-600/15 text-moss-300'
                : 'border-white/8 bg-transparent text-secondary hover:text-slate-200'
            )}
          >
            {l === 'all' ? `All (${total})` : `${l.charAt(0).toUpperCase() + l.slice(1)} (${counts[l] ?? 0})`}
          </button>
        ))}
      </div>

      {/* Taxpayers table */}
      <div className="rounded-xl border border-white/5 bg-navy-900/60">
        <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
          <div>
            <h2 className="text-sm font-medium text-slate-200">
              {levelFilter === 'all' ? 'All taxpayers' : `${levelFilter.charAt(0).toUpperCase() + levelFilter.slice(1)} risk taxpayers`}
            </h2>
            <p className="mt-0.5 text-xs text-muted">
              {filtered.length} record{filtered.length !== 1 ? 's' : ''} · Sorted by risk score
            </p>
          </div>
          <Badge variant={levelFilter !== 'all' ? 'warning' : 'default'}>
            {levelFilter !== 'all' ? `Filtered: ${levelFilter}` : 'All levels'}
          </Badge>
        </div>
        <DataTable
          columns={COLUMNS}
          data={filtered}
          loading={taxpayersLoading}
          pageSize={12}
          rowKey="id"
          emptyMsg="No taxpayers at this risk level"
          onRowClick={row => navigate(`/taxpayers/${row.id}`)}
        />
      </div>
    </PageShell>
  )
}
