/*
 * AnalyticsPage.jsx — Portfolio Analytics
 *
 * This page provides a deeper statistical view of the entire taxpayer portfolio.
 * While the Dashboard (DashboardPage) is designed for daily triage ("who do I
 * audit today?"), the Analytics page is designed for strategic oversight:
 * "Which industries are most non-compliant? Is the average risk score rising
 * over time? Are small businesses or large enterprises more likely to evade?"
 *
 * Sections on this page:
 *   1. KPI cards   — same headline numbers as the dashboard for quick context
 *   2. Trend chart — the average ML risk score plotted over the last 30/90 days or 1 year
 *   3. Risk Band Distribution — a breakdown bar showing Critical/High/Medium/Low/None counts
 *   4. Risk by Sector — horizontal bar chart ranking sectors by average risk score
 *   5. Compliance Flags by Category — which violation types are most prevalent
 *   6. Risk by Turnover Band — does entity size correlate with non-compliance?
 *
 * All data is fetched live from the backend API via React Query hooks.
 */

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

/* Period options for the trend chart time-range selector.
 * Analysts can zoom in (30 days) or zoom out (1 year) to spot short-term
 * spikes or long-term compliance deterioration across the portfolio. */
const PERIODS = [
  { label: '30d', value: '30d' },
  { label: '90d', value: '90d' },
  { label: '1y',  value: '1y'  },
]

/* Tailwind colour classes for each risk band label.
 * Ensures CRITICAL always appears red, LOW appears green, etc.,
 * consistent with the colour scheme used across the whole application. */
const BAND_COLORS = {
  critical: 'text-risk-critical',
  high:     'text-risk-high',
  medium:   'text-risk-medium',
  low:      'text-risk-low',
  none:     'text-muted',
}

/* scoreColor — converts a 0–1 risk score into a hex colour string.
 * Used to colour the bar fills in the HBar component below.
 * Thresholds match the same cut-points used by the ML scoring engine:
 *   ≥ 0.65 → Red    (CRITICAL)
 *   ≥ 0.50 → Orange (HIGH)
 *   ≥ 0.40 → Amber  (MEDIUM)
 *   < 0.40 → Green  (LOW) */
function scoreColor(v) {
  if (v >= 0.65) return '#e03b3b'
  if (v >= 0.50) return '#e07c3b'
  if (v >= 0.40) return '#d4a017'
  return '#5a8a3c'
}

/* ─────────────────────────────────────────────────────────────────────────────
 * HBar — a single horizontal bar row used in several breakdown charts
 *
 * This is the core visual building block of the Analytics page. Each HBar
 * shows one category (e.g. a sector, a violation type, a turnover band) as:
 *   - A label on the left (e.g. "Retail")
 *   - An optional sub-label in the middle (e.g. "42 firms")
 *   - A value on the right (e.g. "73.2%")
 *   - A coloured filled bar underneath, where bar width = value / maxValue
 *
 * The filled bar makes it very easy to compare relative magnitudes at a glance —
 * the most non-compliant sector has a bar that fills the entire width.
 *
 * Props:
 *   label      — the category name shown on the left
 *   value      — the raw numeric value for this row (e.g. 0.73 for a score)
 *   maxValue   — the largest value in the dataset, used to normalise bar width
 *   rightLabel — formatted text shown on the right (e.g. "73.2%")
 *   sub        — small secondary label in the right group (e.g. "42 firms")
 *   color      — the CSS colour of the filled bar
 * ─────────────────────────────────────────────────────────────────────────────
 */
function HBar({ label, value, maxValue, rightLabel, sub, color }) {
  // Calculate what percentage of the maximum this value represents.
  // This drives the bar fill width. Capped at 100% to avoid overflow.
  const pct = maxValue > 0 ? Math.min(100, (value / maxValue) * 100) : 0

  return (
    <div>
      {/* Top row: label on the left, sub + value on the right */}
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className="truncate text-xs text-secondary" title={label}>{label}</span>
        <div className="flex shrink-0 items-center gap-2.5">
          {/* Sub-label: e.g. the number of firms in this sector */}
          {sub && <span className="text-2xs text-muted">{sub}</span>}
          {/* The primary value displayed on the right: e.g. "73.2%" */}
          <span className="font-mono text-xs text-slate-300">{rightLabel}</span>
        </div>
      </div>
      {/* The progress bar: a thin track with a coloured fill.
          The filled portion is proportional to this row's value relative to the max.
          The CSS transition makes the bar animate in smoothly on first render. */}
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.05]">
        <div
          className="h-full rounded-full transition-all duration-700"
          style={{ width: `${pct}%`, background: color || '#5a8a3c' }}
        />
      </div>
    </div>
  )
}

/* ChartCard — a generic container/card for each chart section.
 * Provides a consistent title, optional action area (e.g. period selector),
 * and inner padding. All charts on this page are wrapped in a ChartCard. */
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

/* BarSkeleton — animated loading placeholder shown while data is being fetched.
 * Renders a stack of grey pulsing bars to give the analyst a sense of the
 * chart layout before real data arrives. */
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

/* ─────────────────────────────────────────────────────────────────────────────
 * AnalyticsPage — the root component for the Analytics page
 *
 * Data fetching: five separate API calls run in parallel via React Query.
 * Each has its own loading state so sections load independently
 * (the trend chart can load before the sector breakdown, for example).
 * ─────────────────────────────────────────────────────────────────────────────
 */
export default function AnalyticsPage() {
  // Period selector state — controls the time range on the trend chart
  const [period, setPeriod] = useState('1y')

  // Portfolio-wide summary statistics (totals, compliance rate, distribution)
  const { data: summary,   isLoading: loadSum    } = useAnalyticsSummary()
  // Daily average risk score data points for the selected time period
  const { data: trends,    isLoading: loadTrend  } = useAnalyticsTrends(period)
  // Per-sector average risk scores and entity counts
  const { data: sectors,   isLoading: loadSector } = useSectorBreakdown()
  // Per-turnover-band average risk scores (micro / small / medium / large)
  const { data: turnover,  isLoading: loadTurn   } = useTurnoverBreakdown()
  // Compliance flag counts and impact scores per violation category
  const { data: compFlags, isLoading: loadComp   } = useComplianceSummary()

  // Pull risk distribution object for the band breakdown chart
  const dist  = summary?.risk_distribution ?? {}
  const total = Object.values(dist).reduce((s, v) => s + v, 0) || 1 // guard against division by zero

  // Shape the trend data into the format expected by ScoreHistoryChart
  const trendData = (trends ?? []).map(d => ({ date: d.date, score: d.avg_score }))

  /* Aggregate compliance flags by category.
   * The backend may return multiple rows for the same category (one per period),
   * so we sum them up here. This gives us one total count per violation category.
   * The max_impact field tracks the most severe individual flag within a category.
   *
   * Examples of compliance categories in the KRA context:
   *   - vat_underreporting  (eTIMS sales < VAT return declarations)
   *   - late_filing         (return submitted after the iTax deadline)
   *   - payment_gap         (assessed tax vs actual remittance shortfall)
   *   - etims_gap           (missing or mismatched eTIMS invoice records) */
  const catMap = {}
  ;(compFlags ?? []).forEach(r => {
    if (!catMap[r.category]) catMap[r.category] = { category: r.category, count: 0, max_impact: 0 }
    catMap[r.category].count     += r.count
    catMap[r.category].max_impact = Math.max(catMap[r.category].max_impact, r.avg_impact)
  })
  // Sort categories by total flag count (most prevalent at the top)
  const compCats   = Object.values(catMap).sort((a, b) => b.count - a.count)

  // Pre-compute maxima for normalising bar widths in the HBar charts
  const maxComp    = Math.max(...compCats.map(c => c.count), 1)
  const maxSector  = Math.max(...(sectors ?? []).map(s => s.avg_score), 0.01)
  const maxTurnover = Math.max(...(turnover ?? []).map(t => t.avg_score), 0.01)

  // Average of all trend data points — shown as a reference number below the chart
  const trendAvg = trendData.length
    ? (trendData.reduce((s, d) => s + d.score, 0) / trendData.length * 100).toFixed(1)
    : null

  return (
    <PageShell
      title="Analytics"
      breadcrumbs={[{ label: 'Dashboard', href: '/dashboard' }, { label: 'Analytics' }]}
    >
      {/* ── Section 1: KPI Summary Cards ────────────────────────────────────────
          The same four headline metrics shown on the Dashboard, repeated here
          so the analyst has immediate context without switching pages. */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {/* Total Taxpayers: the full population being monitored by this system */}
        <StatCard
          label="Total Taxpayers"
          value={loadSum ? null : summary?.total_taxpayers?.toLocaleString() ?? '—'}
          icon={<Users />}
          accent="blue"
          loading={loadSum}
        />
        {/* Flagged (High+): entities in CRITICAL or HIGH band, with percentage of portfolio */}
        <StatCard
          label="Flagged (High+)"
          value={loadSum ? null : summary?.flagged_count?.toLocaleString() ?? '—'}
          subtext={loadSum ? null : `${((summary?.flagged_count ?? 0) / (summary?.total_taxpayers || 1) * 100).toFixed(1)}% of portfolio`}
          icon={<ShieldAlert />}
          accent="red"
          loading={loadSum}
        />
        {/* Compliance Rate: percentage of taxpayers with no CRITICAL or HIGH flags */}
        <StatCard
          label="Compliance Rate"
          value={loadSum ? null : `${((summary?.compliance_rate ?? 0) * 100).toFixed(1)}%`}
          icon={<BarChart3 />}
          accent="green"
          loading={loadSum}
        />
        {/* Average Risk Score: mean CRS across all scored taxpayers */}
        <StatCard
          label="Avg Risk Score"
          value={loadSum ? null : `${((summary?.avg_risk_score ?? 0) * 100).toFixed(1)}%`}
          icon={<TrendingUp />}
          accent="amber"
          loading={loadSum}
        />
      </div>

      {/* ── Section 2: Trend Chart + Risk Band Distribution ─────────────────────
          Two charts side by side. The trend chart shows change over time;
          the distribution chart shows the current snapshot breakdown. */}
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">

        {/* ── Trend Chart (2/3 width) ────────────────────────────────────────
            "Average ML Risk Score Over Time"
            Each data point is the mean Composite Risk Score across ALL taxpayers
            on that date, expressed as a percentage (0–100).
            A rising line means the portfolio is becoming MORE non-compliant.
            A falling line means enforcement actions are working.
            The time period can be toggled between 30 days, 90 days, and 1 year.
            The small grey label below the chart shows the period average
            so the analyst can compare periods at a glance. */}
        <ChartCard
          title="Average ML Risk Score Over Time"
          className="lg:col-span-2"
          action={
            // Period selector buttons (30d / 90d / 1y) in the top-right of the card
            <div className="flex gap-1">
              {PERIODS.map(p => (
                <button
                  key={p.value}
                  onClick={() => setPeriod(p.value)}
                  className={clsx(
                    'rounded px-2.5 py-1 font-mono text-2xs transition-colors',
                    period === p.value
                      ? 'border border-moss-600/40 bg-moss-600/20 text-moss-400' // active
                      : 'text-muted hover:text-secondary'                          // inactive
                  )}
                >
                  {p.label}
                </button>
              ))}
            </div>
          }
        >
          {loadTrend ? (
            // Loading placeholder
            <Skeleton className="h-24 w-full" />
          ) : trendData.length >= 1 ? (
            <>
              {/* ScoreHistoryChart renders a simple line chart using the trend data */}
              <ScoreHistoryChart data={trendData} height={96} />
              {/* Footer showing how many data points are shown and the mean score */}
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

        {/* ── Risk Band Distribution (1/3 width) ────────────────────────────
            A visual breakdown of how many taxpayers fall into each risk band
            right now (snapshot of the most recent scoring run).
            RiskDistributionBar renders a proportional coloured bar stack.
            Below it, the exact counts for each band are shown in a small grid.
            This is the same data shown in the doughnut on the dashboard —
            just displayed as numbers for precise reading. */}
        <ChartCard title="Risk Band Distribution">
          {loadSum ? (
            <Skeleton className="h-24 w-full" />
          ) : (
            <>
              {/* Stacked bar: each colour segment is proportional to that band's count */}
              <RiskDistributionBar counts={dist} total={total} />
              {/* Grid of exact counts per band */}
              <div className="mt-3 grid grid-cols-3 gap-y-3">
                {[
                  { key: 'critical', label: 'Critical' },
                  { key: 'high',     label: 'High'     },
                  { key: 'medium',   label: 'Medium'   },
                  { key: 'low',      label: 'Low'      },
                  { key: 'none',     label: 'None'     },
                ].map(b => (
                  <div key={b.key}>
                    {/* Count in the band's colour */}
                    <div className={clsx('font-mono text-base font-medium', BAND_COLORS[b.key])}>
                      {dist[b.key] ?? 0}
                    </div>
                    {/* Band name label */}
                    <div className="text-2xs text-muted">{b.label}</div>
                  </div>
                ))}
              </div>
            </>
          )}
        </ChartCard>
      </div>

      {/* ── Section 3: Risk by Sector + Compliance Flags by Category ────────────
          Two side-by-side charts that help answer "what kinds of taxpayers and
          what kinds of violations are driving the risk?" */}
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">

        {/* ── Risk by Sector ──────────────────────────────────────────────────
            Ranks industry sectors by their average Composite Risk Score.
            Each HBar shows:
              - Sector name (e.g. "Retail", "Finance", "Agriculture")
              - How many firms are in that sector (e.g. "42 firms")
              - The average CRS for that sector as a percentage (e.g. "73.2%")
              - A coloured bar filled to that percentage, relative to the
                highest-scoring sector
            Bar colour encodes severity using the same thresholds as elsewhere.
            This chart answers: "Which industry should KRA audit staff focus on?" */}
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
                  color={scoreColor(s.avg_score)} // Red for high-risk, green for low-risk
                />
              ))}
            </div>
          )}
        </ChartCard>

        {/* ── Compliance Flags by Category ────────────────────────────────────
            Ranks violation types by how many times they appear across the portfolio.
            Each HBar shows:
              - Category name (e.g. "late filing", "vat underreporting")
              - Total count of taxpayers flagged for that violation
              - The maximum individual impact score within that category
                (impact = how much this violation contributes to the CRS; shown
                as a percentage)
            This chart answers: "What is the most common way taxpayers are
            non-compliant? Should KRA focus on VAT underreporting or late filing?"
            In the Kenya context, eTIMS-related gaps and VAT underreporting are
            the two most policy-relevant categories because they directly link to
            the eTIMS electronic invoicing rollout mandated by KRA since 2023. */}
        <ChartCard title="Compliance Flags by Category">
          {loadComp ? <BarSkeleton /> : compCats.length > 0 ? (
            <div className="space-y-3">
              {compCats.slice(0, 12).map(c => (
                <HBar
                  key={c.category}
                  // Replace underscores with spaces so "vat_underreporting" → "vat underreporting"
                  label={c.category.replace(/_/g, ' ')}
                  value={c.count}
                  maxValue={maxComp}
                  rightLabel={c.count.toLocaleString()}
                  // "impact X%" — what percentage of the CRS this category drives on average
                  sub={`impact ${(c.max_impact * 100).toFixed(0)}%`}
                  color="#5a8a3c" // All flag bars use the same green — the bar LENGTH encodes magnitude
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

      {/* ── Section 4: Risk by Turnover Band ────────────────────────────────────
          This section answers a key policy question: do larger or smaller
          businesses pose higher compliance risk?
          KRA uses turnover bands to classify taxpayers:
            Micro  — annual turnover below KSh 1M   (often informal traders)
            Small  — KSh 1M–50M   (SMEs, small retailers)
            Medium — KSh 50M–500M (mid-market companies)
            Large  — over KSh 500M (large corporates, listed companies)

          Each band is shown as a card with:
            - The band name
            - The average CRS for that band (large number in the band's risk colour)
            - A count of how many firms fall in that band
            - A thin progress bar showing that band's score relative to the highest

          The expectation in the model is that micro and small taxpayers may have
          higher-frequency low-value violations (e.g. late filing), while large
          taxpayers may have lower frequency but higher-value violations
          (e.g. transfer pricing, structured VAT underreporting). */}
      <div className="mt-4">
        <ChartCard title="Risk by Turnover Band">
          {loadTurn ? (
            // Loading placeholders — four skeleton cards
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-20 w-full" />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {(turnover ?? []).map(t => {
                // Convert the 0–1 score to a displayed percentage
                const pct = (t.avg_score * 100).toFixed(1)
                // Colour the score number by risk threshold (same as scoreColor function)
                const color = scoreColor(t.avg_score)
                return (
                  <div
                    key={t.turnover_band}
                    className="rounded-lg border border-white/8 bg-white/[0.03] p-4"
                  >
                    {/* Band label: Micro / Small / Medium / Large */}
                    <div className="text-xs text-muted">{t.turnover_band}</div>
                    {/* Average CRS for this turnover band — large and colour-coded by risk level */}
                    <div className="mt-1.5 font-mono text-2xl font-medium" style={{ color }}>
                      {pct}%
                    </div>
                    {/* Sub-label: shows the number of firms in this turnover category */}
                    <div className="mt-1 text-2xs text-muted">avg risk · {t.count} firms</div>
                    {/* Progress bar: how does this band's score compare to the highest-scoring band? */}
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
