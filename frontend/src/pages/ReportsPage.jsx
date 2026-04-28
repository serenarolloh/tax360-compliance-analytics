import { useState } from 'react'
import { PageShell } from '../components/layout/PageShell'
import { Button, Spinner, Badge } from '../components/ui/primitives'
import { RiskPill } from '../components/ui/RiskPill'
import { riskApi, complianceApi, analyticsApi } from '../lib/api'
import {
  FileText, Download, RefreshCw,
  AlertTriangle, ShieldCheck, BarChart3, Users, Mail, Briefcase,
} from 'lucide-react'
import clsx from 'clsx'

// ── CSV export helper ─────────────────────────────────────────
function exportCsv(filename, columns, rows) {
  const header = columns.map(c => c.label).join(',')
  const body   = rows.map(r =>
    columns.map(c => {
      const v = r[c.key] ?? ''
      const s = String(v)
      return s.includes(',') || s.includes('"') || s.includes('\n')
        ? `"${s.replace(/"/g, '""')}"` : s
    }).join(',')
  )
  const blob = new Blob([[header, ...body].join('\n')], { type: 'text/csv' })
  const url  = URL.createObjectURL(blob)
  const a    = document.createElement('a')
  a.href     = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

// ── Report definitions ────────────────────────────────────────
const REPORT_DEFS = [
  {
    id:          'high-risk',
    title:       'High Risk Register',
    icon:        AlertTriangle,
    accentClass: 'text-risk-critical',
    borderClass: 'border-red-700/20',
    bgClass:     'bg-red-950/10',
    description: 'All CRITICAL and HIGH risk taxpayers ranked by score, with violation counts. Use for audit prioritisation.',
    filename:    'high-risk-register.csv',
    columns: [
      { key: 'id',         label: 'Taxpayer ID' },
      { key: 'name',       label: 'Name'        },
      { key: 'sector',     label: 'Sector'      },
      { key: 'risk_band',  label: 'Risk Band'   },
      { key: 'risk_score', label: 'Score'       },
      { key: 'violations', label: 'Violations'  },
    ],
    async fetch() {
      const all = await riskApi.topRisk(500)
      return all.filter(t => t.risk_band === 'CRITICAL' || t.risk_band === 'HIGH')
    },
    preview: (rows) => (
      <table className="data-table w-full">
        <thead>
          <tr>
            <th>Taxpayer</th>
            <th>Sector</th>
            <th>Band</th>
            <th className="text-right">Score</th>
            <th className="text-right">Flags</th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 8).map(r => (
            <tr key={r.id}>
              <td>
                <div className="font-medium text-slate-200">{r.name}</div>
                <div className="font-mono text-2xs text-muted">{r.id}</div>
              </td>
              <td className="text-secondary">{r.sector ?? '—'}</td>
              <td><RiskPill level={r.risk_band?.toLowerCase()} /></td>
              <td className="text-right font-mono text-xs">{(r.risk_score * 100).toFixed(1)}%</td>
              <td className="text-right font-mono text-xs">{r.violations}</td>
            </tr>
          ))}
        </tbody>
      </table>
    ),
  },
  {
    id:          'compliance-violations',
    title:       'Compliance Violations',
    icon:        ShieldCheck,
    accentClass: 'text-amber-400',
    borderClass: 'border-amber-700/20',
    bgClass:     'bg-amber-950/10',
    description: 'All active compliance flags with rule details, severity, period, and estimated tax impact in KSh.',
    filename:    'compliance-violations.csv',
    columns: [
      { key: 'taxpayer_id',   label: 'Taxpayer ID'   },
      { key: 'taxpayer_name', label: 'Name'           },
      { key: 'rule_name',     label: 'Rule'           },
      { key: 'category',      label: 'Category'       },
      { key: 'severity',      label: 'Severity'       },
      { key: 'period',        label: 'Period'         },
      { key: 'amount_ksh',    label: 'Amount (KSh)'   },
      { key: 'status',        label: 'Status'         },
    ],
    async fetch() {
      const res = await complianceApi.results({ limit: 500, skip: 0 })
      return res?.items ?? res ?? []
    },
    preview: (rows) => (
      <table className="data-table w-full">
        <thead>
          <tr>
            <th>Taxpayer</th>
            <th>Rule</th>
            <th>Severity</th>
            <th>Period</th>
            <th className="text-right">Amount</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 8).map(r => (
            <tr key={r.id}>
              <td>
                <div className="font-medium text-slate-200 truncate max-w-[120px]">{r.taxpayer_name ?? r.taxpayer_id}</div>
                <div className="font-mono text-2xs text-muted">{r.taxpayer_id}</div>
              </td>
              <td className="text-secondary text-xs truncate max-w-[140px]">{r.rule_name}</td>
              <td>
                <span className={clsx(
                  'rounded px-1.5 py-0.5 font-mono text-2xs',
                  r.severity === 'critical' ? 'bg-red-950/40 text-risk-critical' :
                  r.severity === 'high'     ? 'bg-orange-950/40 text-risk-high' :
                  r.severity === 'medium'   ? 'bg-yellow-950/40 text-risk-medium' :
                  'bg-green-950/30 text-risk-low'
                )}>
                  {r.severity}
                </span>
              </td>
              <td className="font-mono text-xs text-muted">{r.period ?? '—'}</td>
              <td className="text-right font-mono text-xs">
                {r.amount_ksh ? `${(r.amount_ksh / 1_000_000).toFixed(1)}M` : '—'}
              </td>
              <td>
                <span className="text-2xs text-secondary">{r.status}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    ),
  },
  {
    id:          'sector-risk',
    title:       'Sector Risk Summary',
    icon:        BarChart3,
    accentClass: 'text-moss-400',
    borderClass: 'border-moss-600/20',
    bgClass:     'bg-moss-900/10',
    description: 'Average risk scores by business sector, ranked highest to lowest. Useful for sector-level compliance strategy.',
    filename:    'sector-risk-summary.csv',
    columns: [
      { key: 'sector',    label: 'Sector'          },
      { key: 'avg_score', label: 'Avg Risk Score'  },
      { key: 'count',     label: 'Taxpayer Count'  },
    ],
    async fetch() {
      return analyticsApi.sectorBreak()
    },
    preview: (rows) => (
      <table className="data-table w-full">
        <thead>
          <tr>
            <th>Sector</th>
            <th className="text-right">Avg Score</th>
            <th className="text-right">Taxpayers</th>
            <th>Distribution</th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 8).map(r => {
            const pct = r.avg_score * 100
            const color = pct >= 65 ? '#e03b3b' : pct >= 50 ? '#e07c3b' : pct >= 40 ? '#d4a017' : '#5a8a3c'
            return (
              <tr key={r.sector}>
                <td className="font-medium text-slate-200">{r.sector}</td>
                <td className="text-right font-mono text-xs" style={{ color }}>{pct.toFixed(1)}%</td>
                <td className="text-right font-mono text-xs text-secondary">{r.count}</td>
                <td className="w-32">
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/5">
                    <div className="h-full rounded-full" style={{ width: `${Math.min(100, pct)}%`, background: color }} />
                  </div>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    ),
  },
  {
    id:          'full-register',
    title:       'Full Risk Register',
    icon:        Users,
    accentClass: 'text-blue-400',
    borderClass: 'border-blue-700/20',
    bgClass:     'bg-blue-950/10',
    description: 'Complete taxpayer risk register across all risk bands. Full portfolio view for management reporting.',
    filename:    'full-risk-register.csv',
    columns: [
      { key: 'id',         label: 'Taxpayer ID' },
      { key: 'name',       label: 'Name'        },
      { key: 'sector',     label: 'Sector'      },
      { key: 'risk_band',  label: 'Risk Band'   },
      { key: 'risk_score', label: 'Score'       },
      { key: 'violations', label: 'Violations'  },
    ],
    async fetch() {
      return riskApi.topRisk(500)
    },
    preview: (rows) => (
      <table className="data-table w-full">
        <thead>
          <tr>
            <th>Taxpayer</th>
            <th>Sector</th>
            <th>Band</th>
            <th className="text-right">Score</th>
            <th className="text-right">Flags</th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 8).map(r => (
            <tr key={r.id}>
              <td>
                <div className="font-medium text-slate-200">{r.name}</div>
                <div className="font-mono text-2xs text-muted">{r.id}</div>
              </td>
              <td className="text-secondary">{r.sector ?? '—'}</td>
              <td><RiskPill level={r.risk_band?.toLowerCase()} /></td>
              <td className="text-right font-mono text-xs">{(r.risk_score * 100).toFixed(1)}%</td>
              <td className="text-right font-mono text-xs">{r.violations}</td>
            </tr>
          ))}
        </tbody>
      </table>
    ),
  },
  {
    id:          'discrepancy-notification',
    title:       'Discrepancy Notifications',
    icon:        Mail,
    accentClass: 'text-yellow-400',
    borderClass: 'border-yellow-700/20',
    bgClass:     'bg-yellow-950/10',
    description: 'Medium-risk discrepancy notices for voluntary compliance. Lists taxpayers with eTIMS–iTax gaps, missing returns, or moderate violations. Suitable for issuing voluntary correction invitations before escalation.',
    filename:    'discrepancy-notifications.csv',
    columns: [
      { key: 'taxpayer_id',   label: 'Taxpayer ID'   },
      { key: 'taxpayer_name', label: 'Name'           },
      { key: 'rule_name',     label: 'Rule Triggered' },
      { key: 'category',      label: 'Category'       },
      { key: 'period',        label: 'Period'         },
      { key: 'amount_ksh',    label: 'Est. Gap (KSh)' },
      { key: 'status',        label: 'Status'         },
    ],
    async fetch() {
      const res = await complianceApi.results({ limit: 500, skip: 0, severity: 'medium' })
      return res?.items ?? res ?? []
    },
    preview: (rows) => (
      <table className="data-table w-full">
        <thead>
          <tr>
            <th>Taxpayer</th>
            <th>Rule</th>
            <th>Category</th>
            <th>Period</th>
            <th className="text-right">Est. Gap</th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 8).map(r => (
            <tr key={r.id}>
              <td>
                <div className="font-medium text-slate-200 truncate max-w-[120px]">{r.taxpayer_name ?? r.taxpayer_id}</div>
                <div className="font-mono text-2xs text-muted">{r.taxpayer_id}</div>
              </td>
              <td className="text-secondary text-xs truncate max-w-[130px]">{r.rule_name}</td>
              <td>
                <span className="rounded border border-white/8 px-1.5 py-0.5 font-mono text-2xs text-muted">
                  {r.category ?? '—'}
                </span>
              </td>
              <td className="font-mono text-xs text-muted">{r.period ?? '—'}</td>
              <td className="text-right font-mono text-xs text-yellow-400">
                {r.amount_ksh ? `KSh ${(r.amount_ksh / 1_000).toFixed(0)}K` : '—'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    ),
  },
  {
    id:          'audit-referral-brief',
    title:       'Audit Referral Briefs',
    icon:        Briefcase,
    accentClass: 'text-red-400',
    borderClass: 'border-red-900/30',
    bgClass:     'bg-red-950/15',
    description: 'Formal audit referral dossiers for CRITICAL-risk taxpayers. Includes Composite Risk Score, violation count, sector, and recommended intervention tier. Ready for audit officer assignment and investigation.',
    filename:    'audit-referral-briefs.csv',
    columns: [
      { key: 'id',           label: 'Taxpayer ID'       },
      { key: 'name',         label: 'Name'              },
      { key: 'sector',       label: 'Sector'            },
      { key: 'risk_band',    label: 'Risk Band'         },
      { key: 'risk_score',   label: 'CRS Score'         },
      { key: 'violations',   label: 'Violation Count'   },
      { key: 'intervention', label: 'Intervention Tier' },
    ],
    async fetch() {
      const rows = await riskApi.topRisk(300, 'CRITICAL')
      return rows.map(r => ({
        ...r,
        intervention: 'Audit Referral',
        risk_score:   typeof r.risk_score === 'number' ? parseFloat((r.risk_score * 100).toFixed(1)) : r.risk_score,
      }))
    },
    preview: (rows) => (
      <table className="data-table w-full">
        <thead>
          <tr>
            <th>Taxpayer</th>
            <th>Sector</th>
            <th className="text-right">CRS</th>
            <th className="text-right">Flags</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 8).map(r => (
            <tr key={r.id}>
              <td>
                <div className="font-medium text-slate-200 truncate max-w-[120px]">{r.name}</div>
                <div className="font-mono text-2xs text-muted">{r.id}</div>
              </td>
              <td className="text-secondary text-xs">{r.sector ?? '—'}</td>
              <td className="text-right font-mono text-xs text-red-400 font-semibold">{r.risk_score}%</td>
              <td className="text-right font-mono text-xs text-secondary">{r.violations}</td>
              <td>
                <span className="rounded border border-red-700/30 bg-red-950/30 px-1.5 py-0.5 font-mono text-2xs text-red-300">
                  Audit Referral
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    ),
  },
]

// ── Report card ───────────────────────────────────────────────
function ReportCard({ def }) {
  const [status,  setStatus]  = useState('idle')  // idle | loading | ready | error
  const [data,    setData]    = useState(null)
  const [errMsg,  setErrMsg]  = useState('')
  const Icon = def.icon

  async function generate() {
    setStatus('loading')
    setErrMsg('')
    try {
      const rows = await def.fetch()
      setData(rows)
      setStatus('ready')
    } catch (e) {
      const detail = e.response?.data?.detail
      const msg = Array.isArray(detail)
        ? detail.map(d => d.msg || JSON.stringify(d)).join('; ')
        : (typeof detail === 'string' ? detail : (e.message || 'Failed to fetch report data'))
      setErrMsg(msg)
      setStatus('error')
    }
  }

  function handleExport() {
    if (data) exportCsv(def.filename, def.columns, data)
  }

  return (
    <div className={clsx(
      'card flex flex-col gap-4 border',
      def.borderClass
    )}>
      {/* Header */}
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3">
          <div className={clsx('flex h-9 w-9 items-center justify-center rounded-lg border', def.borderClass, def.bgClass)}>
            <Icon className={clsx('h-4 w-4', def.accentClass)} />
          </div>
          <div>
            <div className="text-sm font-medium text-slate-200">{def.title}</div>
            <div className="text-2xs text-muted">{data ? `${data.length} records` : 'Not generated'}</div>
          </div>
        </div>
        {status === 'ready' && (
          <Badge variant="success" className="text-2xs">Ready</Badge>
        )}
      </div>

      <p className="text-xs text-secondary leading-relaxed">{def.description}</p>

      {/* Error */}
      {status === 'error' && (
        <div className="rounded-md border border-red-700/30 bg-red-950/20 px-3 py-2 text-xs text-red-400">
          {errMsg}
        </div>
      )}

      {/* Preview */}
      {status === 'ready' && data && (
        <div className="overflow-x-auto rounded-lg border border-white/8">
          {def.preview(data)}
          {data.length > 8 && (
            <div className="border-t border-white/8 px-4 py-2 text-center text-2xs text-muted">
              Showing 8 of {data.length} rows · Export CSV for full dataset
            </div>
          )}
        </div>
      )}

      {/* Actions */}
      <div className="mt-auto flex items-center gap-2">
        <Button
          variant={status === 'ready' ? 'secondary' : 'primary'}
          size="sm"
          onClick={generate}
          disabled={status === 'loading'}
        >
          {status === 'loading' ? (
            <><Spinner size="sm" />Generating…</>
          ) : (
            <><RefreshCw className="h-3.5 w-3.5" />{status === 'ready' ? 'Refresh' : 'Generate'}</>
          )}
        </Button>
        {status === 'ready' && (
          <Button variant="secondary" size="sm" onClick={handleExport}>
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </Button>
        )}
      </div>
    </div>
  )
}

// ── Page ──────────────────────────────────────────────────────
export default function ReportsPage() {
  return (
    <PageShell
      title="Reports"
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Reports' }]}
    >
      <div className="mb-4 flex items-center justify-between">
        <p className="text-sm text-secondary">
          Generate and export compliance reports for auditors and management. Reports reflect the current live database state.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {REPORT_DEFS.map(def => (
          <ReportCard key={def.id} def={def} />
        ))}
      </div>

      <div className="mt-6 rounded-lg border border-white/8 bg-white/[0.02] px-5 py-4">
        <div className="flex items-center gap-2.5">
          <FileText className="h-4 w-4 text-muted" />
          <div>
            <div className="text-xs font-medium text-slate-300">Export format</div>
            <div className="mt-0.5 text-2xs text-muted">
              All reports export as UTF-8 CSV compatible with Microsoft Excel and Google Sheets.
              Dates use DD Mon YYYY format. Monetary values are in Kenyan Shillings (KSh).
            </div>
          </div>
        </div>
      </div>
    </PageShell>
  )
}
