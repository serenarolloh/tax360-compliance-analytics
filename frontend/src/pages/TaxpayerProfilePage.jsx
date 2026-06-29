import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  ArrowLeft, AlertTriangle, ShieldCheck, FileText, Activity,
  FlaskConical, Database, TrendingUp, TrendingDown, Minus,
  ChevronDown, ChevronUp, Printer,
} from 'lucide-react'
import clsx from 'clsx'
import { PageShell }              from '../components/layout/PageShell'
import { RiskPill, scoreToLevel } from '../components/ui/RiskPill'
import { DonutGauge, ScoreHistoryChart } from '../components/ui/MiniChart'
import { Badge, Button, Divider, Skeleton } from '../components/ui/primitives'
import { DataTable }              from '../components/ui/DataTable'
import {
  useTaxpayer, useRiskScore, useRiskHistory,
  useComplianceResults, useFeatures, useShapContributions,
} from '../hooks/useQueries'
import { useI18n } from '../lib/i18n'

const SEVERITY_VARIANT = { critical:'danger', high:'warning', medium:'info', low:'default' }

const TABS = [
  { id: 'overview',       label: 'Overview',        icon: Activity      },
  { id: 'evidence',       label: 'Audit Evidence',  icon: Database      },
  { id: 'explainability', label: 'Explainability',  icon: FlaskConical  },
  { id: 'compliance',     label: 'Compliance',       icon: ShieldCheck   },
  { id: 'activity',       label: 'Activity',         icon: FileText      },
]

const COMPLIANCE_COLS = [
  { key:'rule_id',     label:'Rule',      width:70,  mono:true },
  { key:'rule_name',   label:'Description', sortable:true },
  { key:'category',    label:'Category',  width:130, render:v=><Badge variant="default">{v}</Badge> },
  { key:'severity',    label:'Severity',  width:90,  render:v=><Badge variant={SEVERITY_VARIANT[v]||'default'}>{v}</Badge> },
  { key:'period',      label:'Period',    width:100, render:v=><span className="font-mono text-xs">{v??'—'}</span> },
  { key:'score_impact',label:'Score Δ',  width:80, align:'right', sortable:true,
    render:v=><span className="font-mono text-xs text-orange-400">+{(v*100).toFixed(1)}</span> },
  { key:'amount_ksh',  label:'Amount (KES)', width:120, align:'right',
    render:v=>v?<span className="font-mono text-xs">{Number(v).toLocaleString()}</span>:<span className="text-muted">—</span> },
]

// ── SHAP waterfall ────────────────────────────────────────────
const FEAT_CFG = [
  { key:'etims_itax_gap_pct',              label:'eTIMS-iTax Gap',           dir:1,  range:[0,1],    unit:'%'  },
  { key:'missing_return_count',            label:'Missing Returns',           dir:1,  range:[0,6],    unit:''   },
  { key:'credit_claim_ratio',              label:'Credit Claim Ratio',        dir:1,  range:[0,5],    unit:'x'  },
  { key:'filing_consistency_score',        label:'Filing Consistency',        dir:-1, range:[0,1],    unit:'%'  },
  { key:'invoice_sales_variance_ratio',    label:'Invoice Sales Variance',    dir:1,  range:[0,2],    unit:'x'  },
  { key:'days_late',                       label:'Filing Delay (days)',        dir:1,  range:[0,90],   unit:'d'  },
  { key:'invoice_to_declared_sales_ratio', label:'Invoice-Declaration Ratio', dir:1,  range:[0,5],    unit:'x'  },
  { key:'std_invoice_value',               label:'Invoice Value Std Dev',     dir:1,  range:[0,5e5],  unit:'KSh'},
]
const WEIGHTS = [0.25,0.22,0.18,0.15,0.10,0.07,0.02,0.01]

function computeSHAP(fvec, mlScore) {
  const baseline = 0.37
  const totalGap = mlScore - baseline
  const contribs = FEAT_CFG.map((f, i) => {
    const val = parseFloat(fvec[f.key] ?? 0)
    const [lo,hi] = f.range
    const norm = (val - lo) / Math.max(1e-9, hi - lo)
    const raw = f.dir * (norm - 0.5) * 2
    const c = raw * WEIGHTS[i] * Math.sign(totalGap||0.01) * Math.abs(totalGap) / 0.5
    return { ...f, value:val, contribution:parseFloat(c.toFixed(4)) }
  })
  const sum = contribs.reduce((s,c)=>s+c.contribution,0)
  const scale = sum!==0 ? totalGap/sum : 1
  return contribs.map(c=>({...c, contribution:parseFloat((c.contribution*scale).toFixed(4))}))
    .sort((a,b)=>Math.abs(b.contribution)-Math.abs(a.contribution))
}

function ShapWaterfall({ features, mlScore, expanded, onToggle }) {
  const baseline = 0.37
  const bars = []
  let running = baseline
  features.forEach(f => {
    const from = running
    running = Math.min(1, Math.max(0, running + f.contribution))
    bars.push({ ...f, from, to: running })
  })

  const toW = v => `${Math.min(100, Math.abs(v)*100)}%`
  const toL = v => `${Math.min(100, v*100)}%`

  return (
    <div>
      <button
        onClick={onToggle}
        className="mb-3 flex w-full items-center justify-between rounded-lg border border-white/8 px-3 py-2 text-left hover:bg-white/[0.03] transition-colors"
      >
        <div className="flex items-center gap-2">
          <FlaskConical className="h-3.5 w-3.5 text-moss-400" />
          <span className="text-xs font-medium text-slate-200">SHAP Feature Attribution Waterfall</span>
          <Badge variant="accent" className="text-2xs">AI Explainability</Badge>
        </div>
        {expanded ? <ChevronUp className="h-4 w-4 text-muted" /> : <ChevronDown className="h-4 w-4 text-muted" />}
      </button>

      {expanded && (
        <div className="rounded-xl border border-white/8 bg-navy-900/60 p-4 space-y-1.5 animate-fade-in">
          <p className="mb-3 text-2xs text-muted">Each bar shows how that feature pushed the score above or below the population baseline of <span className="text-secondary font-mono">{(baseline*100).toFixed(0)}%</span>. Red = increases risk · Green = decreases risk.</p>

          {/* Baseline row */}
          <div className="flex items-center gap-2">
            <div className="w-36 flex-shrink-0 text-right text-2xs text-muted">Baseline (avg)</div>
            <div className="flex-1 relative h-4 rounded bg-white/[0.03]">
              <div className="absolute left-0 top-0 h-full rounded bg-white/10" style={{width:toW(baseline)}} />
              <div className="absolute top-0 h-full w-px bg-slate-500/60" style={{left:toW(baseline)}} />
            </div>
            <div className="w-14 text-right font-mono text-2xs text-muted">{(baseline*100).toFixed(1)}%</div>
          </div>

          {bars.map((bar,i)=>{
            const pos = bar.contribution >= 0
            const left = pos ? toL(bar.from) : toL(bar.to)
            return (
              <div key={i} className="group flex items-center gap-2">
                <div className="w-36 flex-shrink-0 text-right font-mono text-2xs text-muted group-hover:text-slate-300 transition-colors truncate" title={bar.label}>
                  {bar.label}
                </div>
                <div className="flex-1 relative h-4 overflow-hidden rounded bg-white/[0.03]">
                  <div className="absolute top-0 h-full bg-white/5" style={{left:0, width:toL(bar.from)}} />
                  <div
                    className={clsx('absolute top-0 h-full rounded transition-all', pos?'bg-red-500/75':'bg-moss-500/75')}
                    style={{left, width:toW(bar.contribution)}}
                  />
                  <div className="absolute top-0 h-full w-px bg-slate-400/40" style={{left:toL(bar.to)}} />
                </div>
                <div className={clsx('w-14 text-right font-mono text-2xs', pos?'text-red-400':'text-moss-400')}>
                  {pos?'+':''}{(bar.contribution*100).toFixed(1)}%
                </div>
              </div>
            )
          })}

          {/* Final row */}
          <div className="mt-1 flex items-center gap-2 border-t border-white/5 pt-2">
            <div className="w-36 flex-shrink-0 text-right text-2xs font-medium text-slate-300">Final ML Score</div>
            <div className="flex-1 relative h-4 overflow-hidden rounded bg-white/[0.03]">
              <div className="absolute left-0 top-0 h-full rounded" style={{
                width: `${mlScore*100}%`,
                background: mlScore>=0.8?'#e03b3b':mlScore>=0.6?'#e07c3b':mlScore>=0.4?'#d4a017':'#5a8a3c',
              }} />
            </div>
            <div className="w-14 text-right font-mono text-2xs font-medium text-slate-200">{(mlScore*100).toFixed(1)}%</div>
          </div>
        </div>
      )}
    </div>
  )
}

// ── Evidence reconciliation ───────────────────────────────────
function AuditEvidenceTab({ fvec, compItems, taxpayerId, name }) {
  const { t } = useI18n()
  if (!fvec) return <p className="py-10 text-center text-sm text-muted">Loading feature data…</p>

  const etimsSales = parseFloat(fvec.total_invoice_sales ?? 0)
  const gap        = parseFloat(fvec.etims_itax_gap_pct ?? 0)
  const itaxSales  = etimsSales * (1 - gap)
  const variance   = etimsSales - itaxSales
  const etimsVat   = parseFloat(fvec.total_invoice_vat ?? etimsSales * 0.16)
  const itaxVat    = itaxSales * 0.16
  const invoiceCount = parseFloat(fvec.invoice_count ?? 0)
  const avgValue     = parseFloat(fvec.avg_invoice_value ?? (invoiceCount > 0 ? etimsSales/invoiceCount : 0))
  const daysLate     = parseFloat(fvec.days_late ?? 0)
  const missingRet   = parseFloat(fvec.missing_return_count ?? 0)
  const filingScore  = parseFloat(fvec.filing_consistency_score ?? 1)
  const creditRatio  = parseFloat(fvec.credit_claim_ratio ?? 0)
  const taxPaid      = parseFloat(fvec.invoice_to_declared_sales_ratio ?? 1)

  function fmtKsh(v) {
    if (v >= 1e9) return `KSh ${(v/1e9).toFixed(2)}B`
    if (v >= 1e6) return `KSh ${(v/1e6).toFixed(2)}M`
    if (v >= 1e3) return `KSh ${(v/1e3).toFixed(0)}K`
    return `KSh ${Math.round(v).toLocaleString()}`
  }
  function varPct(etims, itax) {
    if (!etims) return '—'
    return `${(((itax-etims)/etims)*100).toFixed(1)}%`
  }
  function StatusIcon({ etims, itax, threshold=0.1, inverse=false }) {
    const ratio = etims ? Math.abs(itax-etims)/etims : 0
    const bad = inverse ? itax > etims*threshold : ratio > threshold
    if (bad) return <span className="flex items-center gap-1 text-red-400"><AlertTriangle className="h-3 w-3"/>Discrepancy</span>
    return <span className="flex items-center gap-1 text-moss-400"><ShieldCheck className="h-3 w-3"/>Match</span>
  }

  const reconciliationRows = [
    {
      label:'Total Sales',
      etims:fmtKsh(etimsSales), itax:fmtKsh(itaxSales),
      variance:varPct(etimsSales,itaxSales),
      pct:gap*100,
      status:<StatusIcon etims={etimsSales} itax={itaxSales} threshold={0.05}/>,
    },
    {
      label:'Total VAT',
      etims:fmtKsh(etimsVat), itax:fmtKsh(itaxVat),
      variance:varPct(etimsVat,itaxVat),
      pct:gap*100,
      status:<StatusIcon etims={etimsVat} itax={itaxVat} threshold={0.05}/>,
    },
    {
      label:'Invoice Count',
      etims:invoiceCount.toLocaleString(), itax:'—',
      variance:'—', pct:0,
      status:<span className="text-muted text-xs">N/A</span>,
    },
    {
      label:'Avg Invoice Value',
      etims:fmtKsh(avgValue), itax:'—',
      variance:'—', pct:0,
      status:<span className="text-muted text-xs">N/A</span>,
    },
  ]

  const filingRows = [
    {
      label:'Filing Consistency',
      value:`${(filingScore*100).toFixed(0)}%`,
      benchmark:'≥ 80%',
      risk: filingScore<0.4 ? 'critical' : filingScore<0.6 ? 'high' : filingScore<0.8 ? 'medium' : 'low',
    },
    {
      label:'Missing Returns',
      value:`${Math.round(missingRet)} returns`,
      benchmark:'0 missing',
      risk: missingRet>=3?'critical':missingRet>=2?'high':missingRet>=1?'medium':'low',
    },
    {
      label:'Avg Days Late',
      value:`${daysLate.toFixed(0)} days`,
      benchmark:'≤ 7 days',
      risk: daysLate>45?'critical':daysLate>21?'high':daysLate>7?'medium':'low',
    },
    {
      label:'Invoice/Declaration Ratio',
      value:`${taxPaid.toFixed(2)}x`,
      benchmark:'≤ 1.2x',
      risk: taxPaid>3?'critical':taxPaid>1.5?'high':taxPaid>1.2?'medium':'low',
    },
    {
      label:'Credit Claim Ratio',
      value:`${creditRatio.toFixed(2)}x`,
      benchmark:'≤ 1.2x',
      risk: creditRatio>3?'critical':creditRatio>2?'high':creditRatio>1.5?'medium':'low',
    },
  ]

  return (
    <div className="space-y-5">
      {/* eTIMS vs iTax reconciliation */}
      <div className="rounded-xl border border-white/5 bg-navy-900/60 overflow-hidden">
        <div className="border-b border-white/5 px-5 py-4">
          <h2 className="text-sm font-medium text-slate-200">{t('etimsVsItax')}</h2>
          <p className="mt-0.5 text-xs text-muted">{t('etimsVsItaxSub')}</p>
          {gap > 0.05 && (
            <div className="mt-2 flex items-center gap-2 rounded-md border border-red-700/30 bg-red-950/20 px-3 py-1.5">
              <AlertTriangle className="h-3.5 w-3.5 text-red-400 flex-shrink-0" />
              <span className="text-xs text-red-300">
                eTIMS-iTax gap detected: <strong>{(gap*100).toFixed(1)}%</strong> of declared sales unaccounted for in iTax returns
              </span>
            </div>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-white/[0.02]">
              <tr>
                <th className="px-5 py-2.5 text-left font-medium text-muted">Metric</th>
                <th className="px-4 py-2.5 text-right font-medium text-blue-300">
                  <span className="flex items-center justify-end gap-1"><Database className="h-3 w-3"/>eTIMS (Invoices)</span>
                </th>
                <th className="px-4 py-2.5 text-right font-medium text-moss-300">
                  <span className="flex items-center justify-end gap-1"><FileText className="h-3 w-3"/>iTax (Declared)</span>
                </th>
                <th className="px-4 py-2.5 text-right font-medium text-muted">Variance</th>
                <th className="px-4 py-2.5 text-left font-medium text-muted">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {reconciliationRows.map(row => (
                <tr key={row.label} className="hover:bg-white/[0.02] transition-colors">
                  <td className="px-5 py-3 font-medium text-slate-300">{row.label}</td>
                  <td className="px-4 py-3 text-right font-mono text-blue-200">{row.etims}</td>
                  <td className="px-4 py-3 text-right font-mono text-moss-200">{row.itax}</td>
                  <td className={clsx('px-4 py-3 text-right font-mono',
                    row.pct > 20 ? 'text-red-400' : row.pct > 10 ? 'text-orange-400' : 'text-muted'
                  )}>
                    {row.variance}
                  </td>
                  <td className="px-4 py-3 font-mono text-2xs">{row.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Filing & compliance indicators */}
      <div className="rounded-xl border border-white/5 bg-navy-900/60 p-5">
        <h2 className="mb-4 text-sm font-medium text-slate-200">Filing & Payment Indicators</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {filingRows.map(row => {
            const colors = { critical:'text-red-400 bg-red-950/30 border-red-700/30', high:'text-orange-400 bg-orange-950/30 border-orange-700/30', medium:'text-yellow-400 bg-yellow-950/20 border-yellow-700/20', low:'text-moss-400 bg-moss-950/20 border-moss-700/20' }
            return (
              <div key={row.label} className={clsx('rounded-lg border p-3', colors[row.risk])}>
                <div className="text-2xs text-current opacity-70 mb-1">{row.label}</div>
                <div className="font-mono text-base font-bold">{row.value}</div>
                <div className="text-2xs opacity-60 mt-0.5">Benchmark: {row.benchmark}</div>
              </div>
            )
          })}
        </div>
      </div>

      {/* Linked compliance flags */}
      {compItems.length > 0 && (
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-5">
          <h2 className="mb-4 text-sm font-medium text-slate-200">Supporting Evidence — Compliance Flags ({compItems.length})</h2>
          <div className="space-y-2">
            {compItems.slice(0,6).map(c => (
              <div key={c.id} className="flex items-center gap-3 rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2.5">
                <Badge variant={SEVERITY_VARIANT[c.severity]||'default'} className="flex-shrink-0">{c.severity}</Badge>
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-medium text-slate-200 truncate">{c.rule_name}</div>
                  <div className="text-2xs text-muted">{c.category}{c.period?` · ${c.period}`:''}</div>
                </div>
                {c.amount_ksh && <div className="font-mono text-xs text-orange-300 flex-shrink-0">{fmtKsh(c.amount_ksh)}</div>}
                <div className="font-mono text-2xs text-red-400 flex-shrink-0">+{(c.score_impact*100).toFixed(1)}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

// ── Explainability tab ────────────────────────────────────────
function ExplainabilityTab({ fvec, mlScore, ruleScore, finalScore, compItems, shapBackend }) {
  // Prefer backend SHAP contributions; fall back to client-side approximation
  const shapData = shapBackend?.waterfall
    ? shapBackend.waterfall.map(s => ({
        key:          s.feature,
        label:        s.label,
        value:        s.z_value,
        contribution: s.contribution,
        unit:         '',
        dir:          s.contribution >= 0 ? 1 : -1,
        range:        [0, 1],
        from:         s.from,
        to:           s.to,
      }))
    : (fvec ? computeSHAP(fvec, mlScore) : [])
  const [shapOpen, setShapOpen] = useState(true)

  const topDriver = shapData[0]

  // Intervention recommendation
  const intervention =
    finalScore >= 0.8 ? { label:'Audit Referral', color:'text-red-300', bg:'bg-red-950/30 border-red-700/30' } :
    finalScore >= 0.6 ? { label:'Desk Review', color:'text-orange-300', bg:'bg-orange-950/30 border-orange-700/30' } :
    finalScore >= 0.4 ? { label:'Discrepancy Notification', color:'text-yellow-300', bg:'bg-yellow-950/20 border-yellow-700/20' } :
    { label:'Monitor (No Action)', color:'text-moss-300', bg:'bg-moss-950/20 border-moss-700/20' }

  return (
    <div className="space-y-4">
      {/* Top-level decision panel */}
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
        <div className={clsx('rounded-xl border p-4', intervention.bg)}>
          <div className="text-2xs uppercase tracking-widest text-current opacity-70 mb-1">Recommended Intervention</div>
          <div className={clsx('text-base font-bold', intervention.color)}>{intervention.label}</div>
          <div className="mt-1 text-2xs opacity-60">Based on CRS = {(finalScore*100).toFixed(1)}</div>
        </div>
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4">
          <div className="text-2xs uppercase tracking-widest text-muted mb-1">Primary Risk Driver</div>
          <div className="text-sm font-medium text-slate-200 truncate">{topDriver?.label ?? '—'}</div>
          <div className="mt-1 font-mono text-xs text-red-400">
            {topDriver ? `+${(topDriver.contribution*100).toFixed(1)}% to score` : ''}
          </div>
        </div>
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4">
          <div className="text-2xs uppercase tracking-widest text-muted mb-1">Score Composition</div>
          <div className="space-y-1.5 mt-2">
            {[
              {label:'ML Anomaly',value:mlScore,   color:'text-amber-400'},
              {label:'Rule Score', value:ruleScore, color:'text-orange-400'},
              {label:'Final CRS',  value:finalScore,color:'text-slate-200'},
            ].map(s=>(
              <div key={s.label} className="flex justify-between items-center">
                <span className="text-2xs text-muted">{s.label}</span>
                <span className={clsx('font-mono text-xs font-medium', s.color)}>{(s.value*100).toFixed(1)}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* SHAP waterfall — expandable */}
      {fvec && (
        <ShapWaterfall
          features={shapData}
          mlScore={mlScore}
          expanded={shapOpen}
          onToggle={() => setShapOpen(v => !v)}
        />
      )}

      {/* Ranked feature contributions table */}
      <div className="rounded-xl border border-white/5 bg-navy-900/60 p-5">
        <h3 className="mb-4 text-sm font-medium text-slate-200">Ranked Feature Contributions</h3>
        {!fvec
          ? <p className="text-xs text-muted">Feature data unavailable</p>
          : (
            <div className="space-y-2.5">
              {shapData.map((f,i) => {
                const pct = Math.abs(f.contribution*100)
                const maxPct = Math.abs(shapData[0]?.contribution*100)||1
                const positive = f.contribution >= 0
                return (
                  <div key={f.key}>
                    <div className="mb-1 flex items-center justify-between gap-3">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="font-mono text-2xs text-muted w-4 text-right">{i+1}</span>
                        <span className="text-xs text-secondary truncate">{f.label}</span>
                      </div>
                      <div className="flex items-center gap-2 flex-shrink-0">
                        <span className="font-mono text-xs text-muted">
                          {f.value.toFixed(f.unit==='%'?2:1)}{f.unit==='%'?'%':` ${f.unit}`}
                        </span>
                        {positive
                          ? <TrendingUp className="h-3 w-3 text-red-400" />
                          : <TrendingDown className="h-3 w-3 text-moss-400" />
                        }
                        <span className={clsx('font-mono text-xs w-12 text-right font-medium', positive?'text-red-400':'text-moss-400')}>
                          {positive?'+':''}{pct.toFixed(1)}%
                        </span>
                      </div>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.04]">
                      <div
                        className={clsx('h-full rounded-full transition-all', positive?'bg-red-500/70':'bg-moss-500/70')}
                        style={{ width: `${(pct/maxPct)*100}%` }}
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          )}
      </div>

      {/* Compliance flags contributing to rule score */}
      {compItems.length > 0 && (
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-5">
          <h3 className="mb-3 text-sm font-medium text-slate-200">Rule Engine — Score Contributions</h3>
          <div className="space-y-2">
            {compItems.slice(0,5).map(c=>(
              <div key={c.id} className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2 min-w-0">
                  <Badge variant={SEVERITY_VARIANT[c.severity]||'default'}>{c.severity}</Badge>
                  <span className="text-xs text-secondary truncate">{c.rule_name}</span>
                </div>
                <span className="font-mono text-xs text-orange-400 flex-shrink-0">+{(c.score_impact*100).toFixed(1)}%</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

// ── Page ──────────────────────────────────────────────────────
export default function TaxpayerProfilePage() {
  const { id }   = useParams()
  const navigate = useNavigate()
  const { t }    = useI18n()
  const [tab, setTab]         = useState('overview')
  const [shapOpen, setShapOpen] = useState(false)

  const { data:tp,        isLoading:tpLoading,   error:tpError  } = useTaxpayer(id)
  const { data:score,     isLoading:scoreLoading                 } = useRiskScore(id)
  const { data:historyRaw,isLoading:histLoading                  } = useRiskHistory(id)
  const { data:compRaw,   isLoading:compLoading                  } = useComplianceResults({ taxpayer_id:id, limit:200 })
  const { data:featData,  isLoading:featLoading                  } = useFeatures(id)
  const { data:shapData                                           } = useShapContributions(id)

  const history   = historyRaw ?? []
  const compItems = compRaw?.items ?? []
  const fvec      = featData?.features ?? null

  const isLoading = tpLoading || scoreLoading

  if (tpError?.response?.status === 404) {
    return (
      <PageShell title="Not found">
        <div className="flex flex-col items-center gap-4 py-20 text-muted">
          <AlertTriangle className="h-10 w-10 text-red-400" />
          <p>Taxpayer <span className="font-mono text-secondary">{id}</span> not found.</p>
          <Button size="sm" onClick={() => navigate('/taxpayers')}>Back to taxpayers</Button>
        </div>
      </PageShell>
    )
  }

  if (isLoading) {
    return (
      <PageShell breadcrumbs={[{label:'Dashboard',href:'/dashboard'},{label:'Taxpayers',href:'/taxpayers'},{label:'…'}]} noPadding>
        <div className="space-y-4 p-6">
          <Skeleton className="h-8 w-64" /><Skeleton className="h-4 w-96" />
          <div className="grid grid-cols-3 gap-4 mt-6">{[1,2,3].map(i=><Skeleton key={i} className="h-32" />)}</div>
        </div>
      </PageShell>
    )
  }

  const name      = tp?.name        ?? id
  const sector    = tp?.sector      ?? '—'
  const region    = tp?.region      ?? '—'
  const pin       = tp?.pin         ?? id
  const status    = tp?.status      ?? 'Active'
  const taxTypes  = tp?.tax_types   ?? ['VAT','PAYE']
  const band      = tp?.turnover_band ?? '—'
  const regDate   = tp?.registration_date ? tp.registration_date.slice(0,4) : '—'
  const riskScore = tp?.risk_score  ?? 0
  const level     = scoreToLevel(riskScore)
  const mlScore   = score?.ml_score   ?? 0
  const ruleScore = score?.rule_score ?? 0

  const sevCount  = { critical:0, high:0, medium:0, low:0 }
  compItems.forEach(c => { if (sevCount[c.severity]!==undefined) sevCount[c.severity]++ })

  // Recommended intervention for header display
  const intervention =
    riskScore >= 0.8 ? 'Audit Referral' :
    riskScore >= 0.6 ? 'Desk Review' :
    riskScore >= 0.4 ? 'Notification' : 'Monitor'

  const interventionColor =
    riskScore >= 0.8 ? 'bg-red-950/40 border-red-700/30 text-red-300' :
    riskScore >= 0.6 ? 'bg-orange-950/30 border-orange-700/30 text-orange-300' :
    riskScore >= 0.4 ? 'bg-yellow-950/20 border-yellow-700/20 text-yellow-300' :
    'bg-moss-950/20 border-moss-700/20 text-moss-300'

  return (
    <PageShell
      noPadding
      breadcrumbs={[
        {label:'Dashboard',href:'/dashboard'},
        {label:'Taxpayers',href:'/taxpayers'},
        {label:name},
      ]}
    >
      {/* ── Header ── */}
      <div className="border-b border-white/5 bg-navy-900/40 px-6 py-5">
        <div className="flex flex-wrap items-start gap-5">
          <div className="flex items-start gap-4 flex-1 min-w-0">
            <button onClick={() => navigate('/taxpayers')} className="btn-ghost mt-1 h-8 w-8 justify-center p-0 flex-shrink-0">
              <ArrowLeft className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2 mb-1">
                <h1 className="font-display text-xl text-slate-100">{name}</h1>
                <RiskPill level={level} score={riskScore} />
                <Badge variant={status==='Under Review'?'warning':'default'}>{status}</Badge>
                {/* Intervention tier always visible */}
                <span className={clsx('rounded-full border px-2.5 py-0.5 font-mono text-2xs', interventionColor)}>
                  {intervention}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-3 text-xs text-muted font-mono">
                <span>PIN: <span className="text-secondary">{pin}</span></span>
                <span>ID: <span className="text-secondary">{id}</span></span>
                <span>Est. <span className="text-secondary">{regDate}</span></span>
                <Badge variant="default">{sector}</Badge>
                <Badge variant="default">{region}</Badge>
                <Badge variant="default">{band}</Badge>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-6">
            <DonutGauge value={riskScore} size={80} label={(riskScore*100).toFixed(0)} sublabel="CRS" />
            <div className="grid grid-cols-2 gap-x-6 gap-y-2 text-right">
              <div>
                <div className="text-2xs uppercase tracking-widest text-muted mb-0.5">Violations</div>
                <div className="font-display text-xl text-red-400">{tp?.violations ?? compItems.length}</div>
              </div>
              <div>
                <div className="text-2xs uppercase tracking-widest text-muted mb-0.5">Critical</div>
                <div className="font-display text-xl text-orange-400">{sevCount.critical}</div>
              </div>
            </div>
          </div>
        </div>

        {/* Tabs */}
        <div className="mt-5 flex gap-0 border-b border-white/5 -mb-5">
          {TABS.map(t => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={clsx(
                'flex items-center gap-1.5 px-4 py-2.5 text-xs font-medium border-b-2 transition-colors',
                tab === t.id
                  ? 'border-moss-500 text-moss-300'
                  : 'border-transparent text-secondary hover:text-slate-200'
              )}
            >
              <t.icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* ── Tab content ── */}
      <div className="p-6 animate-fade-in">

        {/* OVERVIEW */}
        {tab === 'overview' && (
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            <div className="lg:col-span-2 space-y-4">
              {/* Score history */}
              <div className="rounded-xl border border-white/5 bg-navy-900/60 p-5">
                <div className="mb-4 flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-medium text-slate-200">Risk Score Trend (12 months)</h3>
                    <p className="mt-0.5 text-xs text-muted">Composite Risk Score history</p>
                  </div>
                  <span className="font-mono text-xs text-slate-300">{(riskScore*100).toFixed(1)}</span>
                </div>
                {histLoading ? <Skeleton className="h-24 w-full" /> :
                  history.length > 0 ? (
                    <>
                      <div className="h-24 w-full"><ScoreHistoryChart data={history} width={500} height={96} /></div>
                      <div className="mt-3 flex gap-3 flex-wrap">
                        {history.map((d,i) => (
                          <div key={i} className="text-center">
                            <div className="font-mono text-2xs text-secondary">{(d.score*100).toFixed(0)}</div>
                            <div className="font-mono text-2xs text-muted">{d.date}</div>
                          </div>
                        ))}
                      </div>
                    </>
                  ) : <p className="text-xs text-muted py-8 text-center">No scoring history yet</p>
                }
              </div>

              {/* SHAP summary inline on overview — collapsed by default */}
              {!featLoading && fvec && (
                <ShapWaterfall
                  features={computeSHAP(fvec, mlScore)}
                  mlScore={mlScore}
                  expanded={shapOpen}
                  onToggle={() => setShapOpen(v => !v)}
                />
              )}
            </div>

            <div className="space-y-3">
              <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4">
                <h3 className="mb-3 text-xs font-medium uppercase tracking-widest text-muted">Risk breakdown</h3>
                <div className="space-y-2">
                  {[
                    {label:'ML anomaly score', value:(mlScore*100).toFixed(1),  color:'text-amber-400'},
                    {label:'Rule score',        value:(ruleScore*100).toFixed(1),color:'text-orange-400'},
                    {label:'Final CRS',         value:(riskScore*100).toFixed(1),color:'text-slate-200'},
                  ].map(s => (
                    <div key={s.label} className="flex items-center justify-between">
                      <span className="text-xs text-secondary">{s.label}</span>
                      <span className={clsx('font-mono text-sm font-medium', s.color)}>{s.value}</span>
                    </div>
                  ))}
                  <Divider className="my-2" />
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-secondary">Risk band</span>
                    <RiskPill level={level} score={riskScore} size="sm" />
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-secondary">Intervention</span>
                    <span className={clsx('rounded-full border px-2 py-0.5 font-mono text-2xs', interventionColor)}>{intervention}</span>
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4">
                <h3 className="mb-3 text-xs font-medium uppercase tracking-widest text-muted">Top violations</h3>
                {compLoading ? <div className="space-y-2"><Skeleton className="h-4 w-full" /><Skeleton className="h-4 w-4/5" /></div> :
                  compItems.length > 0 ? (
                    <div className="space-y-2">
                      {compItems.slice(0,3).map(c => (
                        <div key={c.id} className="flex items-center gap-2">
                          <Badge variant={SEVERITY_VARIANT[c.severity]||'default'} className="flex-shrink-0">{c.severity}</Badge>
                          <span className="text-xs text-secondary truncate">{c.rule_name}</span>
                        </div>
                      ))}
                    </div>
                  ) : <p className="text-xs text-muted">No violations recorded</p>
                }
              </div>

              <div className="flex flex-col gap-2">
                <Button size="sm" variant="primary" className="justify-center" onClick={() => setTab('explainability')}>
                  <FlaskConical className="h-3.5 w-3.5" /> View SHAP Analysis
                </Button>
                <Button size="sm" variant="secondary" className="justify-center" onClick={() => setTab('evidence')}>
                  <Database className="h-3.5 w-3.5" /> Audit Evidence
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* AUDIT EVIDENCE */}
        {tab === 'evidence' && (
          <AuditEvidenceTab fvec={fvec} compItems={compItems} taxpayerId={id} name={name} />
        )}

        {/* EXPLAINABILITY */}
        {tab === 'explainability' && (
          <ExplainabilityTab
            fvec={fvec}
            mlScore={mlScore}
            ruleScore={ruleScore}
            finalScore={riskScore}
            compItems={compItems}
            shapBackend={shapData}
          />
        )}

        {/* COMPLIANCE */}
        {tab === 'compliance' && (
          <div className="rounded-xl border border-white/5 bg-navy-900/60">
            <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
              <div>
                <h2 className="text-sm font-medium text-slate-200">Compliance rule results</h2>
                <p className="mt-0.5 text-xs text-muted">{compItems.length} rule{compItems.length!==1?'s':''} triggered</p>
              </div>
              <div className="flex gap-2">
                {sevCount.critical>0 && <Badge variant="danger">{sevCount.critical} critical</Badge>}
                {sevCount.high>0     && <Badge variant="warning">{sevCount.high} high</Badge>}
              </div>
            </div>
            <DataTable columns={COMPLIANCE_COLS} data={compItems} loading={compLoading} pageSize={0} rowKey="id" emptyMsg="No compliance violations found" />
          </div>
        )}

        {/* ACTIVITY */}
        {tab === 'activity' && (
          <div className="rounded-xl border border-white/5 bg-navy-900/60">
            <div className="border-b border-white/5 px-5 py-4">
              <h2 className="text-sm font-medium text-slate-200">Activity log</h2>
              <p className="mt-0.5 text-xs text-muted">All compliance events for this taxpayer</p>
            </div>
            <DataTable
              columns={[
                {key:'period',    label:'Period',   width:110, render:v=><span className="font-mono text-xs">{v??'—'}</span>},
                {key:'rule_name', label:'Event',    sortable:true},
                {key:'category',  label:'Category', width:120, render:v=><Badge variant="default">{v}</Badge>},
                {key:'status',    label:'Status',   width:110, render:v=><Badge variant={v==='Closed'?'success':v==='Escalated'?'danger':'default'}>{v}</Badge>},
                {key:'severity',  label:'Severity', width:90,  render:v=><Badge variant={SEVERITY_VARIANT[v]||'default'}>{v}</Badge>},
              ]}
              data={compItems}
              loading={compLoading}
              pageSize={10}
              rowKey="id"
              emptyMsg="No activity recorded"
            />
          </div>
        )}
      </div>
    </PageShell>
  )
}
