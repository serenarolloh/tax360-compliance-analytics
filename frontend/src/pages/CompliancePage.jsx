import { useState, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { ShieldCheck, BookOpen, AlertTriangle } from 'lucide-react'
import clsx from 'clsx'
import { PageShell }               from '../components/layout/PageShell'
import { StatCard }   from '../components/ui/StatCard'
import { Badge, Button } from '../components/ui/primitives'
import { DataTable }               from '../components/ui/DataTable'
import { useComplianceResults, useComplianceCatalog } from '../hooks/useQueries'

const SEV_ORDER    = { critical: 0, high: 1, medium: 2, low: 3 }
const SEV_VARIANT  = { critical: 'danger', high: 'warning', medium: 'info', low: 'default' }

const RESULTS_COLS = [
  { key: 'taxpayer_id',   label: 'Taxpayer ID', width: 110, mono: true,
    render: v => <span className="font-mono text-xs text-slate-300">{v}</span> },
  { key: 'taxpayer_name', label: 'Taxpayer', sortable: true },
  { key: 'rule_name',     label: 'Rule',      sortable: true },
  { key: 'category',      label: 'Category',  width: 140,
    render: v => <Badge variant="default">{v ?? '—'}</Badge> },
  { key: 'severity',  label: 'Severity',  width: 90, sortable: true,
    render: v => <Badge variant={SEV_VARIANT[v]}>{v}</Badge> },
  { key: 'period',    label: 'Period',    width: 90,
    render: v => <span className="font-mono text-xs">{v ?? '—'}</span> },
  { key: 'score_impact', label: 'Δ Score', width: 80, align: 'right', sortable: true,
    render: v => <span className="font-mono text-xs text-orange-400">+{(v * 100).toFixed(1)}</span> },
  { key: 'amount_ksh', label: 'Amount (KES)', width: 130, align: 'right',
    render: v => v
      ? <span className="font-mono text-xs">{v.toLocaleString()}</span>
      : <span className="text-muted">—</span>,
  },
]

const CATALOG_COLS = [
  { key: 'id',              label: 'Rule ID',       width: 70,  mono: true },
  { key: 'name',            label: 'Rule name',     sortable: true },
  { key: 'category',        label: 'Category',      width: 140,
    render: v => <Badge variant="default">{v ?? '—'}</Badge> },
  { key: 'severity',        label: 'Severity',      width: 90,
    render: v => <Badge variant={SEV_VARIANT[v]}>{v}</Badge> },
  { key: 'triggered_count', label: 'Triggered',     width: 90,  align: 'right', sortable: true,
    render: v => <span className="font-mono text-xs text-slate-300">{v}</span> },
  { key: 'avg_impact',      label: 'Avg Δ Score',   width: 100, align: 'right',
    render: v => <span className="font-mono text-xs text-orange-400">+{(v * 100).toFixed(1)}</span> },
  { key: 'last_triggered',  label: 'Last triggered', width: 120,
    render: v => <span className="font-mono text-xs text-secondary">{v ? v.slice(0, 10) : '—'}</span> },
]

export default function CompliancePage() {
  const navigate = useNavigate()
  const [view,    setView]    = useState('results')
  const [sevFilt, setSevFilt] = useState('all')
  const [catFilt, setCatFilt] = useState('All')

  const { data: resultsData, isLoading: resultsLoading } = useComplianceResults(
    sevFilt !== 'all' ? { severity: sevFilt, limit: 500 } : { limit: 500 }
  )
  const { data: catalog,  isLoading: catalogLoading }  = useComplianceCatalog()

  const allResults = resultsData?.items ?? []
  const totalResults = resultsData?.total ?? 0

  const CATEGORIES = useMemo(() => {
    const cats = new Set(allResults.map(r => r.category).filter(Boolean))
    return ['All', ...cats]
  }, [allResults])

  const filteredResults = useMemo(() => {
    return allResults
      .filter(r => catFilt === 'All' || r.category === catFilt)
      .sort((a, b) => (SEV_ORDER[a.severity] ?? 4) - (SEV_ORDER[b.severity] ?? 4))
  }, [allResults, catFilt])

  const criticalCount = allResults.filter(r => r.severity === 'critical').length
  const highCount     = allResults.filter(r => r.severity === 'high').length
  const totalKES      = allResults.reduce((s, r) => s + (r.amount_ksh || 0), 0)

  return (
    <PageShell
      title="Compliance"
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Compliance' }]}
    >
      {/* Summary */}
      <div className="stagger-children mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Total violations"  value={totalResults}  loading={resultsLoading} />
        <StatCard label="Critical"          value={criticalCount} accent="red"    loading={resultsLoading} />
        <StatCard label="High severity"     value={highCount}     accent="amber"  loading={resultsLoading} />
        <StatCard label="Est. KES at risk"  value={`${(totalKES / 1e6).toFixed(1)}M`} accent="green" loading={resultsLoading} />
      </div>

      {/* View toggle */}
      <div className="mb-4 flex items-center gap-3">
        <div className="flex rounded-lg border border-white/8 bg-navy-800 overflow-hidden">
          {[
            { id: 'results', label: 'Violation results', icon: AlertTriangle },
            { id: 'catalog', label: 'Rule catalog',      icon: BookOpen      },
          ].map(v => (
            <button
              key={v.id}
              onClick={() => setView(v.id)}
              className={clsx(
                'flex items-center gap-1.5 px-4 py-2 text-xs font-medium transition-colors duration-150',
                view === v.id
                  ? 'bg-navy-600 text-slate-200'
                  : 'text-secondary hover:text-slate-200 hover:bg-navy-700/50'
              )}
            >
              <v.icon className="h-3.5 w-3.5" />
              {v.label}
            </button>
          ))}
        </div>

        {view === 'results' && (
          <div className="flex items-center gap-2">
            {['all', 'critical', 'high', 'medium', 'low'].map(s => (
              <button
                key={s}
                onClick={() => setSevFilt(s)}
                className={clsx(
                  'rounded-full border px-3 py-1 text-xs transition-all duration-150',
                  sevFilt === s
                    ? 'border-moss-600/50 bg-moss-600/15 text-moss-300'
                    : 'border-white/8 text-secondary hover:text-slate-200'
                )}
              >
                {s === 'all' ? 'All' : s.charAt(0).toUpperCase() + s.slice(1)}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Category filter */}
      {view === 'results' && (
        <div className="mb-4 flex items-center gap-2 flex-wrap">
          <span className="text-xs text-muted">Category:</span>
          {CATEGORIES.map(c => (
            <button
              key={c}
              onClick={() => setCatFilt(c)}
              className={clsx(
                'rounded-md border px-2.5 py-1 text-xs transition-all duration-150',
                catFilt === c
                  ? 'border-moss-600/50 bg-moss-600/15 text-moss-300'
                  : 'border-white/8 text-muted hover:text-secondary'
              )}
            >
              {c}
            </button>
          ))}
        </div>
      )}

      {/* Table */}
      <div className="rounded-xl border border-white/5 bg-navy-900/60">
        <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
          <div>
            <h2 className="text-sm font-medium text-slate-200">
              {view === 'results' ? 'Violation results' : 'Rule catalog'}
            </h2>
            <p className="mt-0.5 text-xs text-muted">
              {view === 'results'
                ? `${filteredResults.length} result${filteredResults.length !== 1 ? 's' : ''}`
                : `${catalog?.length ?? 0} rules in the engine`}
            </p>
          </div>
          {(sevFilt !== 'all' || catFilt !== 'All') && (
            <button
              onClick={() => { setSevFilt('all'); setCatFilt('All') }}
              className="btn-ghost text-xs text-muted hover:text-red-400"
            >
              Clear filters
            </button>
          )}
        </div>

        {view === 'results' ? (
          <DataTable
            columns={RESULTS_COLS}
            data={filteredResults}
            loading={resultsLoading}
            pageSize={15}
            rowKey="id"
            emptyMsg="No violations match your filters"
            onRowClick={row => navigate(`/taxpayers/${row.taxpayer_id}`)}
          />
        ) : (
          <DataTable
            columns={CATALOG_COLS}
            data={catalog ?? []}
            loading={catalogLoading}
            pageSize={0}
            rowKey="id"
            emptyMsg="Rule catalog empty"
          />
        )}
      </div>
    </PageShell>
  )
}
