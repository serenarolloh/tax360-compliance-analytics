/*
 * AuditTrailPage.jsx — System Audit Trail
 *
 * The Audit Trail is one of the most important pages in the Tax360 system
 * from a governance and accountability perspective.
 *
 * WHY THIS PAGE EXISTS:
 * A common criticism of AI-based decision support systems is that they are
 * "black boxes" — they produce outputs (risk scores) without any traceable
 * explanation of HOW or WHEN a decision was made. The Audit Trail addresses
 * this directly: every single action the system takes is recorded as a
 * timestamped, immutable log entry. This means:
 *
 *   1. TRACEABILITY  — An auditor can look up any taxpayer and see exactly
 *      when they were scored, what their score was at each point in time,
 *      and when compliance flags were raised against them.
 *
 *   2. ACCOUNTABILITY — If a KRA officer is questioned ("why was this entity
 *      referred for audit?"), they can point to a specific log entry that
 *      records the ML model's output and the resulting flag.
 *
 *   3. LEGAL DEFENSIBILITY — In a dispute or tribunal, the audit trail
 *      provides documentary evidence that the system followed a consistent,
 *      rule-based process rather than arbitrary human decisions.
 *
 *   4. SYSTEM MONITORING — Supervisors can verify that the scoring pipeline
 *      is running on schedule and that flags are being created correctly.
 *
 * Two types of events are logged:
 *   SCORED       — the ML model ran and assigned a Composite Risk Score to a taxpayer
 *   FLAG_CREATED — a compliance rule was triggered and a violation flag was raised
 *
 * The page shows a paginated, filterable, searchable timeline of all events,
 * displayed in chronological order (most recent first).
 */

import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ClipboardList, Search, ChevronRight, RefreshCw, ShieldCheck, Activity } from 'lucide-react'
import clsx from 'clsx'
import { PageShell } from '../components/layout/PageShell'
import { Badge, Button, Skeleton } from '../components/ui/primitives'
import { useAuditTrail } from '../hooks/useQueries'
import { useI18n } from '../lib/i18n'

/* ─────────────────────────────────────────────────────────────────────────────
 * EVENT_CONFIG — visual configuration for each event type
 *
 * This maps each audit event type to the icon, badge colour, label, and
 * background style used when rendering it in the timeline.
 *
 * SCORED:       Shown in blue — represents the ML scoring pipeline running.
 *               Every time the system re-scores the portfolio, a SCORED event
 *               is created for each taxpayer with their new risk score and band.
 *
 * FLAG_CREATED: Shown in orange — represents a compliance rule being triggered.
 *               This happens when a specific violation is detected (e.g.
 *               "VAT underreporting detected", "late filing in March 2024").
 * ─────────────────────────────────────────────────────────────────────────────
 */
const EVENT_CONFIG = {
  SCORED: {
    icon:    Activity,   // Activity line chart icon — represents a scoring calculation
    variant: 'info',
    label:   'Scored',
    color:   'text-blue-400',
    bg:      'bg-blue-950/30 border-blue-700/20',
  },
  FLAG_CREATED: {
    icon:    ShieldCheck, // Shield icon — represents a compliance violation being flagged
    variant: 'warning',
    label:   'Flag Created',
    color:   'text-orange-400',
    bg:      'bg-orange-950/30 border-orange-700/20',
  },
}

/* bandColor — returns the text colour class for a given risk band label.
 * Used to highlight the risk band metadata chip in red/orange/yellow/green. */
function bandColor(band) {
  return band==='CRITICAL'?'text-red-400':band==='HIGH'?'text-orange-400':band==='MEDIUM'?'text-yellow-400':'text-moss-400'
}

/* severityVariant — maps a flag severity level to the Badge component's variant prop.
 * Ensures "critical" flags get a red badge, "high" gets orange, etc. */
function severityVariant(sev) {
  return sev==='critical'?'danger':sev==='high'?'warning':sev==='medium'?'info':'default'
}

/* ─────────────────────────────────────────────────────────────────────────────
 * EventRow — a single event entry in the audit trail timeline
 *
 * Each row represents one recorded system action. The layout is:
 *   [icon circle] [entity name + taxpayer ID + event detail] [timestamp]
 *                 [metadata chips: band, score, category, severity, status]
 *
 * Clicking anywhere on the row navigates to that taxpayer's 360° profile.
 *
 * Column meanings:
 *   event_type      — SCORED or FLAG_CREATED (shown as the badge label)
 *   taxpayer_name   — the registered name of the entity this event relates to
 *   taxpayer_id     — the KRA PIN of that entity (iTax unique reference)
 *   detail          — a human-readable description, e.g.
 *                     "Scored with CRS 0.74 → CRITICAL" or
 *                     "VAT underreporting flag raised (High)"
 *   created_at      — the UTC timestamp when this event was logged.
 *                     Displayed in Kenya locale (en-KE, Africa/Nairobi) for
 *                     local readability (e.g. "15 Jun 2025, 10:32")
 *   metadata        — a JSON object with extra detail that varies by event type:
 *     For SCORED:        { risk_band: "HIGH", final_score: 0.74 }
 *     For FLAG_CREATED:  { category: "vat_underreporting", severity: "high",
 *                          status: "open" }
 * ─────────────────────────────────────────────────────────────────────────────
 */
function EventRow({ event, onClick }) {
  // Look up the visual config for this event type (icon, colour, label)
  const cfg  = EVENT_CONFIG[event.event_type] || EVENT_CONFIG.SCORED
  const Icon = cfg.icon

  // Boolean shorthand: is this a SCORED event (vs FLAG_CREATED)?
  // Used to decide which metadata chips to show
  const isScore = event.event_type === 'SCORED'

  const meta  = event.metadata || {} // Extra detail attached to this event

  // Parse the ISO timestamp and format it for Kenya locale display
  const dt    = event.created_at ? new Date(event.created_at) : null
  const dateStr  = dt ? dt.toLocaleDateString('en-KE',{day:'2-digit',month:'short',year:'numeric'}) : '—'
  const timeStr  = dt ? dt.toLocaleTimeString('en-KE',{hour:'2-digit',minute:'2-digit'}) : ''

  return (
    <div
      className={clsx('group flex items-start gap-4 border-b border-white/[0.03] px-5 py-3.5 hover:bg-white/[0.02] transition-colors cursor-pointer')}
      onClick={onClick} // Click → navigate to the taxpayer's 360° profile
    >
      {/* ── Timeline dot: icon inside a coloured circle ──
          Blue circle = SCORED event, Orange circle = FLAG_CREATED event.
          The icon inside reinforces the event type visually. */}
      <div className="relative flex flex-col items-center mt-0.5">
        <div className={clsx('flex h-7 w-7 items-center justify-center rounded-full border flex-shrink-0', cfg.bg)}>
          <Icon className={clsx('h-3.5 w-3.5', cfg.color)} />
        </div>
      </div>

      {/* ── Main content area ── */}
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              {/* Event type badge: "Scored" or "Flag Created" */}
              <Badge variant={cfg.variant} className="text-2xs">{cfg.label}</Badge>
              {/* Taxpayer name — the registered business/individual name */}
              <span className="text-xs font-medium text-slate-200 truncate">{event.taxpayer_name}</span>
              {/* Taxpayer ID — the KRA PIN used in iTax to uniquely identify this entity */}
              <span className="font-mono text-2xs text-muted">{event.taxpayer_id}</span>
            </div>
            {/* Detail: a plain-English description of what the system did.
                e.g. "ML model scored this entity; final CRS = 0.74 (HIGH)"
                     "Compliance flag raised: VAT underreporting [HIGH severity]" */}
            <p className="mt-1 text-xs text-secondary">{event.detail}</p>
          </div>

          {/* Timestamp — date on top, time below, right-aligned.
              Formatted for Kenya (Africa/Nairobi) so the time is in EAT (+3).
              Having exact timestamps is critical for the audit trail's legal validity. */}
          <div className="text-right flex-shrink-0">
            <div className="font-mono text-2xs text-secondary">{dateStr}</div>
            <div className="font-mono text-2xs text-muted">{timeStr}</div>
          </div>
        </div>

        {/* ── Metadata chips ─────────────────────────────────────────────────
            Small tags below the main detail text that surface the most important
            structured data from the metadata JSON field.
            What is shown depends on the event type:

            For SCORED events:
              - "Band: CRITICAL" (coloured by risk level)
              - "Score: 74.3%"   (the actual CRS numeric value)

            For FLAG_CREATED events:
              - Category badge (e.g. "vat_underreporting")
              - Severity badge  (e.g. "high" — styled danger/warning/info)
              - "Status: open"  (whether this flag has been reviewed/resolved) */}
        <div className="mt-2 flex flex-wrap gap-1.5">
          {/* SCORED: show risk band in its characteristic colour */}
          {isScore && meta.risk_band && (
            <span className={clsx('font-mono text-2xs font-medium', bandColor(meta.risk_band))}>
              Band: {meta.risk_band}
            </span>
          )}
          {/* SCORED: show the final CRS numeric value as a percentage */}
          {isScore && meta.final_score != null && (
            <span className="font-mono text-2xs text-muted">
              Score: {(meta.final_score*100).toFixed(1)}%
            </span>
          )}
          {/* FLAG_CREATED: show which violation category was triggered */}
          {!isScore && meta.category && (
            <Badge variant="default" className="text-2xs">{meta.category}</Badge>
          )}
          {/* FLAG_CREATED: show the severity of this particular flag */}
          {!isScore && meta.severity && (
            <Badge variant={severityVariant(meta.severity)} className="text-2xs">{meta.severity}</Badge>
          )}
          {/* FLAG_CREATED: show whether the flag is still open or has been reviewed */}
          {!isScore && meta.status && (
            <span className="font-mono text-2xs text-muted">Status: {meta.status}</span>
          )}
        </div>
      </div>

      {/* Chevron arrow — only visible on hover, to hint that the row is clickable */}
      <ChevronRight className="h-4 w-4 text-muted opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0 mt-1" />
    </div>
  )
}

/* ─────────────────────────────────────────────────────────────────────────────
 * AuditTrailPage — the root component for the Audit Trail page
 *
 * State:
 *   eventFilt — which event type to show: 'all', 'SCORED', or 'FLAG_CREATED'
 *   searchQ   — free-text search that filters by taxpayer ID, name, or detail
 *   page      — current page number (0-indexed) for pagination
 *
 * Pagination:
 *   Events are paginated at 50 per page. Pagination is server-side —
 *   the `skip` and `limit` parameters are sent to the API so we don't
 *   load thousands of events at once.
 *
 * Client-side search:
 *   The search box filters the CURRENT PAGE of results only (client-side).
 *   This gives instant responsiveness without a new API call on every keystroke.
 *   For deeper search across all pages, the analyst would use the event type
 *   filter to narrow the dataset first.
 * ─────────────────────────────────────────────────────────────────────────────
 */
export default function AuditTrailPage() {
  const navigate = useNavigate()
  const { t }    = useI18n()

  // Which event type filter is active
  const [eventFilt, setEventFilt] = useState('all')
  // Free-text search value
  const [searchQ,   setSearchQ]   = useState('')
  // Current page (0 = first page)
  const [page,      setPage]      = useState(0)
  const PAGE_SIZE = 50 // Number of events per page

  // Build the API query parameters from current filter + page state
  const params = {
    limit: PAGE_SIZE,
    skip:  page * PAGE_SIZE,
    // Only include event_type param if a specific filter is selected
    ...(eventFilt !== 'all' ? { event_type: eventFilt } : {}),
  }

  // Fetch audit trail events from the backend
  const { data, isLoading, refetch } = useAuditTrail(params)

  /* Apply the client-side search filter to the current page of results.
   * The search matches against taxpayer ID (KRA PIN), taxpayer name, or
   * the event detail text — making it easy to find events for a specific entity. */
  const events = (data?.items ?? []).filter(e =>
    !searchQ ||
    e.taxpayer_id?.toLowerCase().includes(searchQ.toLowerCase()) ||
    e.taxpayer_name?.toLowerCase().includes(searchQ.toLowerCase()) ||
    e.detail?.toLowerCase().includes(searchQ.toLowerCase())
  )

  // Total event count across all pages (used for pagination)
  const total = data?.total ?? 0
  const totalPages = Math.ceil(total / PAGE_SIZE)

  // Count specific event types on the current page for the stat cards
  const scored      = (data?.items??[]).filter(e=>e.event_type==='SCORED').length
  const flagCreated = (data?.items??[]).filter(e=>e.event_type==='FLAG_CREATED').length

  return (
    <PageShell
      title="Audit Trail"
      subtitle={t('auditTrailSub')}
      breadcrumbs={[{label:'Dashboard',href:'/dashboard'},{label:'Audit Trail'}]}
      actions={
        // Refresh button: re-fetches the current page and resets to page 0
        <Button size="sm" variant="secondary" onClick={() => { refetch(); setPage(0) }}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </Button>
      }
    >
      {/* ── Summary stat cards ──────────────────────────────────────────────────
          Three quick counts at the top so the analyst can see the volume of
          activity before reading the timeline in detail.
          "Total Events" is the server-side count (across all pages, not just
          the current page of 50) to give an accurate picture of total activity. */}
      <div className="mb-4 grid grid-cols-3 gap-3">

        {/* Total events in the database (all pages combined) */}
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4">
          <div className="text-xs text-muted mb-1">Total Events (this page)</div>
          <div className="font-mono text-xl font-bold text-slate-200">
            {isLoading ? <Skeleton className="h-6 w-12 inline-block" /> : total.toLocaleString()}
          </div>
        </div>

        {/* Count of SCORED events on the current page.
            A high scoring count means the ML pipeline has run recently and
            freshly assessed the portfolio. */}
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4">
          <div className="text-xs text-muted mb-1">Scoring Events</div>
          <div className="font-mono text-xl font-bold text-blue-400">
            {isLoading ? <Skeleton className="h-6 w-12 inline-block" /> : scored}
          </div>
        </div>

        {/* Count of FLAG_CREATED events on the current page.
            Each flag represents a specific compliance violation being detected.
            A high flag count means many violations were identified in the
            most recent scoring run. */}
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4">
          <div className="text-xs text-muted mb-1">Flag Events</div>
          <div className="font-mono text-xl font-bold text-orange-400">
            {isLoading ? <Skeleton className="h-6 w-12 inline-block" /> : flagCreated}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-white/5 bg-navy-900/60 overflow-hidden">
        {/* ── Toolbar: Search + Event Type Filter ─────────────────────────────
            Two controls for narrowing the timeline:
            1. Search box — instant text filter on the current page
            2. Event type buttons — server-side filter (triggers a new API call) */}
        <div className="flex flex-wrap items-center gap-3 border-b border-white/5 px-5 py-3">
          <ClipboardList className="h-4 w-4 text-muted flex-shrink-0" />

          {/* Free-text search: filters the visible rows by taxpayer ID, name, or detail text.
              Useful for quickly finding all events related to a specific entity. */}
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" />
            <input
              type="text"
              placeholder="Search taxpayer ID, name, or detail…"
              value={searchQ}
              onChange={e => setSearchQ(e.target.value)}
              className="input-base pl-8 py-1.5 text-xs w-full"
            />
          </div>

          {/* Event type filter buttons.
              "All events"   — shows both SCORED and FLAG_CREATED events together
              "Scoring"      — shows only ML model scoring events (blue)
              "Flags"        — shows only compliance violation flags (orange)
              Changing this filter resets pagination to page 0 since the dataset changes. */}
          <div className="flex gap-1">
            {[
              {val:'all',         label:'All events'},
              {val:'SCORED',      label:'Scoring'},
              {val:'FLAG_CREATED',label:'Flags'},
            ].map(f => (
              <button
                key={f.val}
                onClick={() => { setEventFilt(f.val); setPage(0) }}
                className={clsx(
                  'rounded px-2.5 py-1 text-2xs font-medium transition-colors',
                  eventFilt===f.val
                    ? 'bg-moss-600/20 border border-moss-600/40 text-moss-300' // Active filter
                    : 'border border-transparent text-muted hover:text-secondary'
                )}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        {/* ── Timeline ────────────────────────────────────────────────────────
            The main audit log list. Each entry is an EventRow component.
            Events are displayed most-recent-first (the API returns them
            in reverse chronological order by created_at).
            Clicking any row navigates to that taxpayer's full 360° profile. */}
        <div className="divide-y divide-white/[0.03]">
          {isLoading ? (
            // Loading skeleton: show placeholder rows while the API responds
            Array.from({length:8}).map((_,i)=>(
              <div key={i} className="flex items-start gap-4 px-5 py-4">
                <Skeleton className="h-7 w-7 rounded-full flex-shrink-0" />
                <div className="flex-1 space-y-2">
                  <Skeleton className="h-4 w-56" />
                  <Skeleton className="h-3 w-96" />
                </div>
              </div>
            ))
          ) : events.length === 0 ? (
            // Empty state: no events match the current filter + search
            <div className="flex flex-col items-center gap-3 py-16 text-muted">
              <ClipboardList className="h-8 w-8 opacity-40" />
              <p className="text-sm">No audit events found</p>
            </div>
          ) : events.map((event, i) => (
            // Render each event as an EventRow.
            // Key uses event type + timestamp + index to ensure uniqueness
            // even if two events happen at the exact same millisecond.
            <EventRow
              key={`${event.event_type}-${event.created_at}-${i}`}
              event={event}
              // Clicking navigates to the taxpayer's 360° profile
              onClick={() => navigate(`/taxpayers/${event.taxpayer_id}`)}
            />
          ))}
        </div>

        {/* ── Pagination controls ─────────────────────────────────────────────
            Only shown when there are more than 50 events (more than one page).
            Shows "Page X of Y · N total events" so the analyst knows where
            they are in the full log. Prev/Next buttons are disabled at the
            boundaries to prevent over-fetching. */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between border-t border-white/5 px-5 py-3">
            <span className="text-xs text-muted">
              Page {page+1} of {totalPages} · {total.toLocaleString()} total events
            </span>
            <div className="flex gap-2">
              {/* Previous page — disabled if we're already on the first page */}
              <Button size="sm" variant="secondary" disabled={page===0} onClick={()=>setPage(p=>p-1)}>
                ← Prev
              </Button>
              {/* Next page — disabled if we're already on the last page */}
              <Button size="sm" variant="secondary" disabled={page>=totalPages-1} onClick={()=>setPage(p=>p+1)}>
                Next →
              </Button>
            </div>
          </div>
        )}
      </div>
    </PageShell>
  )
}
