import { useState, useMemo } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Search, Filter, Download, Users } from 'lucide-react'
import clsx from 'clsx'
import { PageShell }                from '../components/layout/PageShell'
import { DataTable }                from '../components/ui/DataTable'
import { RiskPill, RiskBar, scoreToLevel } from '../components/ui/RiskPill'
import { StatCard }   from '../components/ui/StatCard'
import { Badge, Button }  from '../components/ui/primitives'
import { useTaxpayers, useRiskDistribution } from '../hooks/useQueries'

const RISK_LEVELS = ['All risk levels', 'Critical', 'High', 'Medium', 'Low', 'None']

const COLUMNS = [
  {
    key: 'pin', label: 'PIN', width: 130, mono: true,
    render: v => <span className="font-mono text-xs text-slate-300">{v}</span>,
  },
  { key: 'name', label: 'Taxpayer name', sortable: true },
  {
    key: 'sector', label: 'Sector', width: 130,
    render: v => <Badge variant="default">{v ?? '—'}</Badge>,
  },
  {
    key: 'region', label: 'Region', width: 100,
    render: v => <span className="text-xs text-secondary">{v ?? '—'}</span>,
  },
  {
    key: 'risk_score', label: 'Risk score', width: 170, sortable: true,
    render: (v, row) => (
      <div className="space-y-1 pr-2">
        <RiskPill level={row.risk_band ?? scoreToLevel(v)} score={v} size="sm" />
        <RiskBar score={v} />
      </div>
    ),
  },
  {
    key: 'violations', label: 'Violations', width: 80, align: 'center', sortable: true,
    render: v => (
      <span className={clsx('font-mono text-xs', v > 0 ? 'text-red-400' : 'text-muted')}>
        {v}
      </span>
    ),
  },
  {
    key: 'status', label: 'Status', width: 110,
    render: v => (
      <Badge variant={v === 'Under Review' ? 'warning' : 'default'}>{v}</Badge>
    ),
  },
]

export default function TaxpayersPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [query,  setQuery]  = useState(searchParams.get('q') || '')
  const [sector, setSector] = useState('All sectors')
  const [risk,   setRisk]   = useState('All risk levels')
  const [showFilters, setShowFilters] = useState(false)

  const { data: listData, isLoading } = useTaxpayers({
    limit: 500,
    q: query || undefined,
    sector: sector !== 'All sectors' ? sector : undefined,
  })

  const { data: distrib } = useRiskDistribution()

  const taxpayers = listData?.items ?? []
  const total     = listData?.total ?? 0

  const SECTORS = useMemo(() => {
    const sects = new Set(taxpayers.map(t => t.sector).filter(Boolean))
    return ['All sectors', ...sects]
  }, [taxpayers])

  const filtered = useMemo(() => {
    if (risk === 'All risk levels') return taxpayers
    return taxpayers.filter(t => (t.risk_band ?? scoreToLevel(t.risk_score)) === risk.toLowerCase())
  }, [taxpayers, risk])

  const counts = distrib?.counts ?? {}

  return (
    <PageShell
      title="Taxpayers"
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Taxpayers' }]}
      actions={
        <Button size="sm" variant="secondary">
          <Download className="h-3.5 w-3.5" /> Export CSV
        </Button>
      }
    >
      {/* Summary strip */}
      <div className="stagger-children mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Total registered"   value={total.toLocaleString()}                    icon={<Users />}  loading={isLoading} />
        <StatCard label="Critical risk"      value={counts.critical ?? 0}  accent="red"        loading={isLoading} />
        <StatCard label="Under review"       value={taxpayers.filter(t => t.status === 'Under Review').length} accent="amber" loading={isLoading} />
        <StatCard label="Filtered results"   value={filtered.length.toLocaleString()} accent="default" loading={isLoading} />
      </div>

      {/* Search + filter bar */}
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="flex min-w-[200px] flex-1 items-center gap-2 rounded-md border border-white/8 bg-navy-800 px-3 py-2 focus-within:border-moss-600/50">
          <Search className="h-3.5 w-3.5 text-slate-500 flex-shrink-0" />
          <input
            type="text"
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="Search name, PIN, or ID…"
            className="flex-1 bg-transparent text-sm text-slate-200 placeholder-slate-600 outline-none"
          />
          {query && (
            <button onClick={() => setQuery('')} className="text-slate-500 hover:text-slate-300 text-xs">✕</button>
          )}
        </div>

        <Button
          size="sm"
          variant={showFilters ? 'primary' : 'secondary'}
          onClick={() => setShowFilters(f => !f)}
        >
          <Filter className="h-3.5 w-3.5" />
          Filters {showFilters ? '▲' : '▼'}
        </Button>
      </div>

      {/* Filter dropdowns */}
      {showFilters && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-white/5 bg-navy-800/50 p-3 animate-fade-in">
          {[
            { label: 'Sector',     value: sector, set: setSector, opts: SECTORS    },
            { label: 'Risk level', value: risk,   set: setRisk,   opts: RISK_LEVELS },
          ].map(f => (
            <div key={f.label} className="flex items-center gap-2">
              <span className="text-xs text-muted">{f.label}</span>
              <select
                value={f.value}
                onChange={e => f.set(e.target.value)}
                className="rounded border border-white/8 bg-navy-700 px-2 py-1.5 text-xs text-slate-200 outline-none focus:border-moss-600/50"
              >
                {f.opts.map(o => <option key={o}>{o}</option>)}
              </select>
            </div>
          ))}
          <button
            onClick={() => { setSector('All sectors'); setRisk('All risk levels'); setQuery('') }}
            className="btn-ghost text-xs text-muted hover:text-red-400"
          >
            Clear all
          </button>
        </div>
      )}

      {/* Table */}
      <div className="rounded-xl border border-white/5 bg-navy-900/60">
        <DataTable
          columns={COLUMNS}
          data={filtered}
          loading={isLoading}
          pageSize={15}
          rowKey="id"
          emptyMsg="No taxpayers match your filters"
          onRowClick={row => navigate(`/taxpayers/${row.id}`)}
        />
      </div>
    </PageShell>
  )
}
