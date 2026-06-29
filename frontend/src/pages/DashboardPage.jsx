/*
 * DashboardPage.jsx — Triage Center
 *
 * This is the main landing page for Tax360. It gives a KRA analyst an
 * immediate, at-a-glance picture of the entire taxpayer portfolio:
 *   1. Four headline KPI cards (Revenue at Risk, Flagged Entities, etc.)
 *   2. A doughnut chart breaking down the population by risk band
 *   3. A "Global Risk Map" heatmap — average risk scored by sector × region
 *   4. A ranked risk queue — the highest-risk entities sorted by their
 *      Composite Risk Score, with a recommended action for each.
 *
 * All data is fetched live from the backend API via React Query hooks.
 * The page is intentionally designed to mirror a KRA audit workflow:
 * an analyst opens the dashboard, sees the critical entities at a glance,
 * and clicks through to the detailed 360° view for investigation.
 */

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

/* ─────────────────────────────────────────────────────────────────────────────
 * HeatCard — a single KPI summary tile
 *
 * These four coloured cards sit at the very top of the dashboard. Each one
 * surfaces a single headline number that an auditor would want to see
 * immediately without having to drill down into any table.
 *
 * Props:
 *   label    — the short title shown above the number (e.g. "Revenue at Risk")
 *   value    — the formatted number or string to display in large text
 *   subtext  — a small explanatory line below the number
 *   icon     — a lucide icon that visually identifies the metric
 *   gradient — a Tailwind CSS class that colours the card background
 *   loading  — if true, replaces the value with a grey animated placeholder
 *              (skeleton) while the API request is in flight
 * ─────────────────────────────────────────────────────────────────────────────
 */
function HeatCard({ label, value, subtext, icon: Icon, gradient, loading }) {
  return (
    <div className={clsx(
      'relative overflow-hidden rounded-xl border border-white/10 p-5',
      gradient
    )}>
      {/* Subtle grid pattern layered behind the card content — purely decorative */}
      <div className="pointer-events-none absolute inset-0 opacity-[0.06]">
        <svg className="h-full w-full"><defs><pattern id={`hgrid-${label}`} width="16" height="16" patternUnits="userSpaceOnUse"><path d="M16 0L0 0 0 16" fill="none" stroke="white" strokeWidth="0.5"/></pattern></defs><rect width="100%" height="100%" fill={`url(#hgrid-${label})`}/></svg>
      </div>
      <div className="relative">
        <div className="mb-3 flex items-start justify-between">
          {/* Card title, e.g. "REVENUE AT RISK" */}
          <p className="text-xs font-medium text-white/70 uppercase tracking-wider">{label}</p>
          {/* Icon in the top-right corner — e.g. a dollar sign, shield, or activity graph */}
          {Icon && <Icon className="h-4 w-4 text-white/40" />}
        </div>
        {/* Show a pulsing grey bar while data loads, then display the real value */}
        {loading
          ? <div className="h-8 w-28 animate-pulse rounded bg-white/10" />
          : <p className="font-mono text-2xl font-bold text-white leading-none">{value ?? '—'}</p>
        }
        {/* Subtext: a short label that gives context to the number */}
        {subtext && <p className="mt-1.5 text-xs text-white/55">{subtext}</p>}
      </div>
    </div>
  )
}

/* ─────────────────────────────────────────────────────────────────────────────
 * RiskDonut — doughnut chart showing how the taxpayer population is distributed
 *             across the five risk bands
 *
 * The five bands are: CRITICAL / HIGH / MEDIUM / LOW / NONE.
 * In the KRA context, CRITICAL and HIGH entities are the ones that should be
 * escalated to audit or desk review. The donut makes this proportion instantly
 * visible — a larger red segment means a greater share of the portfolio needs
 * urgent attention.
 *
 * The number in the centre of the hole shows the total count of entities that
 * are either CRITICAL or HIGH ("flagged"), so the most important number is
 * always front and centre.
 * ─────────────────────────────────────────────────────────────────────────────
 */

// Colour mapping for each risk band — intentionally traffic-light styled
// so that CRITICAL is red, HIGH is orange, MEDIUM is amber, LOW is green
const DONUT_COLORS = {
  critical: '#e03b3b',
  high:     '#e07c3b',
  medium:   '#d4a017',
  low:      '#5a8a3c',
  none:     '#374151',
}

/* CustomTooltip — the small popup that appears when you hover over a slice
 * It shows the band name, the raw count, and what percentage that band
 * represents of the total population.
 */
const CustomTooltip = ({ active, payload }) => {
  if (!active || !payload?.length) return null
  const d = payload[0]
  return (
    <div className="rounded-lg border border-white/10 bg-navy-800 px-3 py-2 shadow-lg">
      <p className="text-xs font-medium text-slate-200">{d.name}</p>
      <p className="font-mono text-sm" style={{ color: d.payload.fill }}>
        {/* Show count and the percentage share of total taxpayers */}
        {d.value.toLocaleString()} <span className="text-muted text-xs">({((d.value / d.payload.total) * 100).toFixed(1)}%)</span>
      </p>
    </div>
  )
}

function RiskDonut({ distribution, loading }) {
  // While the API is loading, show a circular grey placeholder
  if (loading) return <div className="flex h-48 items-center justify-center"><div className="h-32 w-32 animate-pulse rounded-full bg-white/5" /></div>

  // Guard against division-by-zero if no taxpayers have been scored yet
  const total = Object.values(distribution).reduce((s, v) => s + v, 0) || 1

  // Build the data array in a fixed order (Critical first, None last)
  // so the donut always reads consistently from most-severe to least-severe
  const data = [
    { name: 'Critical', key: 'critical' },
    { name: 'High',     key: 'high'     },
    { name: 'Medium',   key: 'medium'   },
    { name: 'Low',      key: 'low'      },
    { name: 'None',     key: 'none'     },
  ]
    // Attach the actual count and colour for each band
    .map(d => ({ ...d, value: distribution[d.key] ?? 0, fill: DONUT_COLORS[d.key], total }))
    // Remove bands with zero entities so they don't create invisible slivers
    .filter(d => d.value > 0)

  // "Flagged" count = entities in either the CRITICAL or HIGH band
  // These are the taxpayers that need immediate KRA attention
  const flagged = (distribution.critical ?? 0) + (distribution.high ?? 0)

  return (
    <div className="relative">
      <ResponsiveContainer width="100%" height={200}>
        <PieChart>
          <Pie
            data={data}
            cx="50%"
            cy="50%"
            innerRadius={58}   // The hole in the doughnut — shows the centre label
            outerRadius={88}   // Outer edge of the coloured ring
            paddingAngle={2}   // Small gap between slices so each band is visually distinct
            dataKey="value"
            stroke="none"
          >
            {/* Render each slice in its risk-band colour */}
            {data.map((entry, i) => (
              <Cell key={i} fill={entry.fill} />
            ))}
          </Pie>
          <Tooltip content={<CustomTooltip />} />
        </PieChart>
      </ResponsiveContainer>

      {/* Centre label — floating over the donut hole.
          Shows the total number of entities that are flagged (CRITICAL + HIGH).
          This is the most actionable single number on this chart. */}
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-mono text-xl font-bold text-slate-100">{flagged}</span>
        <span className="text-2xs text-muted">flagged</span>
      </div>

      {/* Compact legend below the chart — shows each band, its colour dot,
          and the raw count so an analyst can read exact numbers quickly */}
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

/* ─────────────────────────────────────────────────────────────────────────────
 * GlobalRiskMap — a colour-coded matrix of average risk score by sector × region
 *
 * This is a cross-tabulation heatmap. Rows = industry sectors (e.g. Retail,
 * Manufacturing, Finance). Columns = geographic regions within Kenya
 * (e.g. Nairobi, Mombasa, Kisumu).
 *
 * Each cell shows the average Composite Risk Score (0–100) for all taxpayers
 * that belong to that sector AND that region. The cell colour encodes urgency:
 *   Red    ≥ 65  → CRITICAL — this sector-region combination needs immediate audit focus
 *   Orange 50–65 → HIGH
 *   Amber  40–50 → MEDIUM
 *   Green  < 40  → LOW / acceptable compliance
 *
 * Why is this useful? A KRA unit head can look at this map and immediately
 * decide where to concentrate audit resources — e.g. "Manufacturing in Nairobi
 * is CRITICAL, so we deploy a team there first."
 * ─────────────────────────────────────────────────────────────────────────────
 */

// Returns the Tailwind classes for a cell based on its average risk score
function cellStyle(score) {
  if (score >= 0.65) return 'bg-red-700/60 text-red-200 border-red-600/40'     // CRITICAL
  if (score >= 0.50) return 'bg-orange-700/60 text-orange-200 border-orange-600/40' // HIGH
  if (score >= 0.40) return 'bg-yellow-700/50 text-yellow-200 border-yellow-600/40' // MEDIUM
  if (score > 0)     return 'bg-moss-800/50 text-moss-200 border-moss-700/40'   // LOW
  return 'bg-white/[0.02] text-slate-600 border-white/5'                        // No data
}

function GlobalRiskMap({ data, loading }) {
  // Show skeleton rows while data loads
  if (loading) return <div className="space-y-1.5">{Array.from({length:4}).map((_,i) => <Skeleton key={i} className="h-7 w-full" />)}</div>
  const cells = data ?? []
  if (!cells.length) return <p className="py-6 text-center text-xs text-muted">No risk map data</p>

  // Extract unique sectors for the row headers
  const sectors = [...new Set(cells.map(c => c.sector))].sort()

  // Choose the top 7 regions by total entity count so the table doesn't overflow
  const regionTotals = {}
  cells.forEach(c => { regionTotals[c.region] = (regionTotals[c.region] || 0) + c.count })
  const regions = Object.entries(regionTotals).sort((a,b)=>b[1]-a[1]).slice(0,7).map(([r])=>r)

  // Build a fast lookup map so we can find a cell by "sector::region" in O(1)
  const lookup = {}
  cells.forEach(c => { lookup[`${c.sector}::${c.region}`] = c })

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-0.5 text-2xs">
        <thead>
          <tr>
            {/* Top-left corner label explaining the axes */}
            <th className="py-1 pr-2 text-left font-medium text-muted w-24">Sector ↓ / Region →</th>
            {/* Column headers: region names (truncated to 7 chars to save space) */}
            {regions.map(r => <th key={r} className="px-1 py-1 text-center font-medium text-muted whitespace-nowrap">{r.slice(0,7)}</th>)}
          </tr>
        </thead>
        <tbody>
          {sectors.map(sector => (
            <tr key={sector}>
              {/* Row header: the industry sector name */}
              <td className="py-0.5 pr-2 text-secondary font-medium truncate">{sector.slice(0,14)}</td>
              {regions.map(region => {
                const cell = lookup[`${sector}::${region}`]
                const score = cell?.avg_score ?? 0
                return (
                  <td key={region} className="px-0.5 py-0.5">
                    {/* Each cell shows the score as a whole number (0–100).
                        The colour is set by cellStyle() based on the risk threshold.
                        Hovering shows a tooltip with full detail and firm count. */}
                    <div
                      className={clsx('rounded border px-1 py-1 text-center font-mono transition-all hover:scale-105 hover:z-10 cursor-default', cellStyle(score))}
                      title={cell ? `${sector} × ${region}: ${(score*100).toFixed(1)}% · ${cell.count} firms` : 'No data'}
                    >
                      {/* Show the score as a percentage integer, or a dot if no data */}
                      {cell ? `${(score*100).toFixed(0)}` : '·'}
                    </div>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
      {/* Colour key below the table so the reader knows what each shade means */}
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

/* ─────────────────────────────────────────────────────────────────────────────
 * QUEUE_COLS — column definitions for the Ranked Risk Queue table
 *
 * This table lists the top 50 highest-risk taxpayers, sorted by their
 * Composite Risk Score (CRS). It is the primary action list for a KRA
 * compliance officer — effectively saying "here are the entities you should
 * look at first today."
 *
 * Columns:
 *   #           — simple row index so the analyst knows their place in the list
 *   Taxpayer ID — the KRA PIN (Personal Identification Number) assigned to each
 *                 entity in the iTax system. This is the unique tax reference.
 *   Entity      — the registered business or individual name
 *   Sector      — the industry sector (e.g. Retail, Finance, Agriculture)
 *   CRS         — Composite Risk Score. This is the output of the machine-learning
 *                 model. It combines filing behaviour, payment gaps, VAT invoice
 *                 discrepancies, eTIMS anomalies, and network centrality into a
 *                 single 0–100 score. It also shows a colour-coded risk band pill
 *                 (CRITICAL / HIGH / MEDIUM / LOW / NONE) and a filled progress bar.
 *   Flags       — number of individual compliance violations detected for this entity
 *                 (e.g. late filing, under-declared VAT, missing eTIMS records)
 *   Action      — the recommended KRA enforcement action, derived directly from the
 *                 risk band (see logic below)
 * ─────────────────────────────────────────────────────────────────────────────
 */
const QUEUE_COLS = [
  // Row number — just a visual counter, not a database field
  { key: 'rank',      label: '#',           width: 36,  align: 'center',
    render: (_, row, idx) => <span className="font-mono text-2xs text-muted">{(idx??0)+1}</span> },

  // KRA PIN — the unique taxpayer identifier used in iTax
  { key: 'id',        label: 'Taxpayer ID', width: 110, mono: true },

  // Registered business or individual name
  { key: 'name',      label: 'Entity',      sortable: true },

  // Industry sector shown as a badge for quick visual scanning
  { key: 'sector',    label: 'Sector',      width: 110,
    render: v => <Badge variant="default">{v}</Badge> },

  /* CRS = Composite Risk Score — the ML model's final output.
   * This column renders two visual elements:
   *   1. A RiskPill — a coloured badge showing the band (e.g. "HIGH") and the
   *      numeric score (e.g. 0.74 displayed as "74").
   *   2. A RiskBar — a thin horizontal progress bar filled to the score level,
   *      coloured by the risk band so the severity is visible at a glance. */
  { key: 'risk_score', label: 'CRS',        width: 160, sortable: true,
    render: v => (
      <div className="space-y-1 pr-2">
        <RiskPill level={scoreToLevel(v)} score={v} size="sm" />
        <RiskBar score={v} />
      </div>
    )},

  // Number of individual compliance flags / violations detected for this taxpayer.
  // Displayed in red if there are any flags, or a dash if none.
  { key: 'violations', label: 'Flags', width: 60, align: 'center', sortable: true,
    render: v => v > 0
      ? <span className="font-mono text-xs text-red-400 font-medium">{v}</span>
      : <span className="font-mono text-xs text-muted">—</span>,
  },

  /* Action — the recommended KRA enforcement step, derived from the risk band.
   * This makes the system actionable: instead of just showing a number, Tax360
   * tells the analyst exactly what to do next for each entity.
   *
   * CRITICAL → "Audit Referral"  — escalate to a full field audit team
   * HIGH     → "Desk Review"     — a senior compliance officer reviews
   *                                the entity's iTax filing history
   * MEDIUM   → "Notification"    — send the taxpayer an automated
   *                                compliance reminder / query letter
   * else     → "Monitor"         — no immediate action; keep observing
   *
   * This mapping mirrors the KRA's real escalation framework so the prototype
   * is directly comparable to live operational practice. */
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

/* ─────────────────────────────────────────────────────────────────────────────
 * DashboardPage — the root component for the Triage Center page
 *
 * Data is fetched from three separate API endpoints in parallel:
 *   useAnalyticsSummary() — portfolio-wide KPIs (totals, rates, distribution)
 *   useTopRisk(50)        — the 50 highest-risk individual taxpayers
 *   useRiskMap()          — the sector × region average scores for the heatmap
 *
 * React Query handles caching, loading states, and error retries automatically.
 * The `refetch` functions allow the user to manually refresh all three datasets
 * at once by clicking the "Refresh" button.
 * ─────────────────────────────────────────────────────────────────────────────
 */
export default function DashboardPage() {
  const navigate = useNavigate()
  const { t } = useI18n() // i18n hook — supports Swahili / English switching

  // Fetch portfolio summary stats (flagged count, compliance rate, risk distribution, etc.)
  const { data: summary,  isLoading: sumLoading,  refetch: refetchSummary } = useAnalyticsSummary()
  // Fetch the ranked list of the top 50 highest-risk taxpayers
  const { data: topRisk,  isLoading: riskLoading, refetch: refetchRisk   } = useTopRisk(50)
  // Fetch the sector × region average risk data for the heatmap
  const { data: riskMap,  isLoading: mapLoading,  refetch: refetchMap    } = useRiskMap()

  // Pull the risk distribution object out of the summary (or default to empty)
  const dist = summary?.risk_distribution ?? {}

  // Format the Revenue at Risk figure into readable KSh amounts
  // (B = billions, M = millions — typical scale for KRA assessments)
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
        // Refresh button: triggers all three data queries to re-fetch simultaneously
        <Button size="sm" variant="secondary" onClick={() => { refetchSummary(); refetchRisk(); refetchMap() }}>
          <RefreshCw className="h-3.5 w-3.5" />
          {t('refresh')}
        </Button>
      }
    >
      {/* ── Section 1: Four KPI Heat Cards ──────────────────────────────────────
          These are the first thing an analyst sees. Each card surfaces one
          critical portfolio metric so leadership can assess overall compliance
          health without reading any tables. */}
      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">

        {/* Card 1: Revenue at Risk
            The estimated Kenya Shilling value of tax revenue that could be lost
            from all CRITICAL and HIGH-risk entities if they are not investigated.
            Calculated by the backend from the entities' declared turnover and
            their risk scores. */}
        <HeatCard
          label={t('revenueAtRisk')}
          value={revAtRisk > 0 ? revStr : '—'}
          subtext={t('criticalHighFlags')}
          icon={DollarSign}
          gradient="bg-gradient-to-br from-red-950/80 to-red-900/40"
          loading={sumLoading}
        />

        {/* Card 2: Flagged Entities
            The count of taxpayers whose CRS puts them in the CRITICAL or HIGH band.
            Also shows the percentage of the total portfolio these entities represent.
            This number drives audit resource allocation decisions. */}
        <HeatCard
          label={t('flaggedEntities')}
          value={summary?.flagged_count?.toLocaleString()}
          subtext={`${summary ? ((summary.flagged_count/summary.total_taxpayers)*100).toFixed(1) : '—'}% ${t('ofPortfolio')}`}
          icon={AlertTriangle}
          gradient="bg-gradient-to-br from-orange-950/70 to-orange-900/30"
          loading={sumLoading}
        />

        {/* Card 3: Compliance Rate
            The percentage of taxpayers who have no CRITICAL or HIGH risk flags —
            i.e., they are broadly meeting their KRA obligations (filing returns
            on time, paying correct VAT, matching eTIMS records, etc.).
            Higher is better. */}
        <HeatCard
          label={t('complianceRate')}
          value={summary ? `${(summary.compliance_rate*100).toFixed(1)}%` : null}
          subtext={t('filingCompliance')}
          icon={ShieldCheck}
          gradient="bg-gradient-to-br from-moss-950/70 to-moss-900/30"
          loading={sumLoading}
        />

        {/* Card 4: Average Risk Score
            The mean Composite Risk Score across the entire taxpayer portfolio,
            expressed as a percentage (0% = perfect compliance, 100% = maximum risk).
            A rising average over time is an early warning that compliance
            is deteriorating across the board. */}
        <HeatCard
          label={t('avgRiskScore')}
          value={summary ? `${(summary.avg_risk_score*100).toFixed(1)}` : null}
          subtext={t('compositeRiskScore')}
          icon={Activity}
          gradient="bg-gradient-to-br from-blue-950/70 to-blue-900/30"
          loading={sumLoading}
        />
      </div>

      {/* ── Section 2: Doughnut Chart + Global Risk Map ─────────────────────────
          Two panels side by side. The doughnut gives a population overview;
          the heatmap shows WHERE in Kenya the highest-risk clusters are. */}
      <div className="mb-5 grid grid-cols-1 gap-4 lg:grid-cols-3">

        {/* Left panel (1/3 width): Population Risk Doughnut
            Visualises how many taxpayers fall into each risk band.
            The centre number shows the total count of flagged (CRITICAL+HIGH) entities. */}
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-5">
          <div className="mb-2 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-medium text-slate-200">{t('populationRisk')}</h2>
              {/* Shows how many taxpayers have been scored by the ML model */}
              <p className="text-xs text-muted">{summary?.total_taxpayers?.toLocaleString()} {t('entitiesScored')}</p>
            </div>
            {/* "LIVE" badge indicates this data reflects the current scoring run */}
            <Badge variant="accent">{t('live')}</Badge>
          </div>
          <RiskDonut distribution={dist} loading={sumLoading} />
        </div>

        {/* Right panel (2/3 width): Global Risk Map heatmap
            A matrix of sectors (rows) × regions (columns). Each cell is
            colour-coded by the average CRS for taxpayers in that combination.
            This helps the KRA identify which industries in which counties
            need the most audit attention. */}
        <div className="lg:col-span-2 rounded-xl border border-white/5 bg-navy-900/60 p-5">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <div className="flex items-center gap-2">
                <MapPin className="h-4 w-4 text-moss-400" />
                <h2 className="text-sm font-medium text-slate-200">{t('globalRiskMap')}</h2>
              </div>
              <p className="mt-0.5 text-xs text-muted">{t('riskMapSub')}</p>
            </div>
            {/* Link to the full Analytics page for deeper drill-down */}
            <Button size="sm" variant="ghost" onClick={() => navigate('/analytics')}>
              {t('fullAnalytics')} →
            </Button>
          </div>
          <GlobalRiskMap data={riskMap} loading={mapLoading} />
        </div>
      </div>

      {/* ── Section 3: Ranked Risk Queue ────────────────────────────────────────
          A paginated table of the 50 highest-risk taxpayers sorted by CRS.
          This is the primary work list for a compliance officer.
          Clicking any row navigates to that taxpayer's full 360° profile page. */}
      <div className="rounded-xl border border-white/5 bg-navy-900/60">
        <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
          <div>
            <h2 className="text-sm font-medium text-slate-200">{t('rankedRiskQueue')}</h2>
            {/* Subtitle explains what this table is: the ranked action list */}
            <p className="mt-0.5 text-xs text-muted">{t('rankedRiskQueueSub')}</p>
          </div>
          <div className="flex items-center gap-2">
            <Badge variant="warning">{t('live')}</Badge>
            {/* Link to the full taxpayer list page if the analyst wants to see more */}
            <Button size="sm" variant="ghost" onClick={() => navigate('/taxpayers')}>
              {t('viewAll')} →
            </Button>
          </div>
        </div>
        {/* DataTable renders the QUEUE_COLS defined above.
            onRowClick navigates to the taxpayer's 360° view using their KRA PIN. */}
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
