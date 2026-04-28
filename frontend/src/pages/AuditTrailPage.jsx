import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ClipboardList, Search, ChevronRight, RefreshCw, ShieldCheck, Activity } from 'lucide-react'
import clsx from 'clsx'
import { PageShell } from '../components/layout/PageShell'
import { Badge, Button, Skeleton } from '../components/ui/primitives'
import { useAuditTrail } from '../hooks/useQueries'
import { useI18n } from '../lib/i18n'

const EVENT_CONFIG = {
  SCORED: {
    icon:    Activity,
    variant: 'info',
    label:   'Scored',
    color:   'text-blue-400',
    bg:      'bg-blue-950/30 border-blue-700/20',
  },
  FLAG_CREATED: {
    icon:    ShieldCheck,
    variant: 'warning',
    label:   'Flag Created',
    color:   'text-orange-400',
    bg:      'bg-orange-950/30 border-orange-700/20',
  },
}

function bandColor(band) {
  return band==='CRITICAL'?'text-red-400':band==='HIGH'?'text-orange-400':band==='MEDIUM'?'text-yellow-400':'text-moss-400'
}

function severityVariant(sev) {
  return sev==='critical'?'danger':sev==='high'?'warning':sev==='medium'?'info':'default'
}

function EventRow({ event, onClick }) {
  const cfg  = EVENT_CONFIG[event.event_type] || EVENT_CONFIG.SCORED
  const Icon = cfg.icon
  const isScore = event.event_type === 'SCORED'
  const meta  = event.metadata || {}
  const dt    = event.created_at ? new Date(event.created_at) : null
  const dateStr  = dt ? dt.toLocaleDateString('en-KE',{day:'2-digit',month:'short',year:'numeric'}) : '—'
  const timeStr  = dt ? dt.toLocaleTimeString('en-KE',{hour:'2-digit',minute:'2-digit'}) : ''

  return (
    <div
      className={clsx('group flex items-start gap-4 border-b border-white/[0.03] px-5 py-3.5 hover:bg-white/[0.02] transition-colors cursor-pointer')}
      onClick={onClick}
    >
      {/* Timeline dot */}
      <div className="relative flex flex-col items-center mt-0.5">
        <div className={clsx('flex h-7 w-7 items-center justify-center rounded-full border flex-shrink-0', cfg.bg)}>
          <Icon className={clsx('h-3.5 w-3.5', cfg.color)} />
        </div>
      </div>

      {/* Content */}
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <Badge variant={cfg.variant} className="text-2xs">{cfg.label}</Badge>
              <span className="text-xs font-medium text-slate-200 truncate">{event.taxpayer_name}</span>
              <span className="font-mono text-2xs text-muted">{event.taxpayer_id}</span>
            </div>
            <p className="mt-1 text-xs text-secondary">{event.detail}</p>
          </div>
          <div className="text-right flex-shrink-0">
            <div className="font-mono text-2xs text-secondary">{dateStr}</div>
            <div className="font-mono text-2xs text-muted">{timeStr}</div>
          </div>
        </div>

        {/* Metadata chips */}
        <div className="mt-2 flex flex-wrap gap-1.5">
          {isScore && meta.risk_band && (
            <span className={clsx('font-mono text-2xs font-medium', bandColor(meta.risk_band))}>
              Band: {meta.risk_band}
            </span>
          )}
          {isScore && meta.final_score != null && (
            <span className="font-mono text-2xs text-muted">
              Score: {(meta.final_score*100).toFixed(1)}%
            </span>
          )}
          {!isScore && meta.category && (
            <Badge variant="default" className="text-2xs">{meta.category}</Badge>
          )}
          {!isScore && meta.severity && (
            <Badge variant={severityVariant(meta.severity)} className="text-2xs">{meta.severity}</Badge>
          )}
          {!isScore && meta.status && (
            <span className="font-mono text-2xs text-muted">Status: {meta.status}</span>
          )}
        </div>
      </div>

      <ChevronRight className="h-4 w-4 text-muted opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0 mt-1" />
    </div>
  )
}

export default function AuditTrailPage() {
  const navigate = useNavigate()
  const { t }    = useI18n()

  const [eventFilt, setEventFilt] = useState('all')
  const [searchQ,   setSearchQ]   = useState('')
  const [page,      setPage]      = useState(0)
  const PAGE_SIZE = 50

  const params = {
    limit: PAGE_SIZE,
    skip:  page * PAGE_SIZE,
    ...(eventFilt !== 'all' ? { event_type: eventFilt } : {}),
  }

  const { data, isLoading, refetch } = useAuditTrail(params)

  const events = (data?.items ?? []).filter(e =>
    !searchQ ||
    e.taxpayer_id?.toLowerCase().includes(searchQ.toLowerCase()) ||
    e.taxpayer_name?.toLowerCase().includes(searchQ.toLowerCase()) ||
    e.detail?.toLowerCase().includes(searchQ.toLowerCase())
  )
  const total = data?.total ?? 0

  const totalPages = Math.ceil(total / PAGE_SIZE)

  const scored      = (data?.items??[]).filter(e=>e.event_type==='SCORED').length
  const flagCreated = (data?.items??[]).filter(e=>e.event_type==='FLAG_CREATED').length

  return (
    <PageShell
      title="Audit Trail"
      subtitle={t('auditTrailSub')}
      breadcrumbs={[{label:'Dashboard',href:'/dashboard'},{label:'Audit Trail'}]}
      actions={
        <Button size="sm" variant="secondary" onClick={() => { refetch(); setPage(0) }}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </Button>
      }
    >
      {/* Stats */}
      <div className="mb-4 grid grid-cols-3 gap-3">
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4">
          <div className="text-xs text-muted mb-1">Total Events (this page)</div>
          <div className="font-mono text-xl font-bold text-slate-200">
            {isLoading ? <Skeleton className="h-6 w-12 inline-block" /> : total.toLocaleString()}
          </div>
        </div>
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4">
          <div className="text-xs text-muted mb-1">Scoring Events</div>
          <div className="font-mono text-xl font-bold text-blue-400">
            {isLoading ? <Skeleton className="h-6 w-12 inline-block" /> : scored}
          </div>
        </div>
        <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4">
          <div className="text-xs text-muted mb-1">Flag Events</div>
          <div className="font-mono text-xl font-bold text-orange-400">
            {isLoading ? <Skeleton className="h-6 w-12 inline-block" /> : flagCreated}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-white/5 bg-navy-900/60 overflow-hidden">
        {/* Toolbar */}
        <div className="flex flex-wrap items-center gap-3 border-b border-white/5 px-5 py-3">
          <ClipboardList className="h-4 w-4 text-muted flex-shrink-0" />

          {/* Search */}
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

          {/* Event type filter */}
          <div className="flex gap-1">
            {[
              {val:'all',    label:'All events'},
              {val:'SCORED', label:'Scoring'},
              {val:'FLAG_CREATED', label:'Flags'},
            ].map(f => (
              <button
                key={f.val}
                onClick={() => { setEventFilt(f.val); setPage(0) }}
                className={clsx(
                  'rounded px-2.5 py-1 text-2xs font-medium transition-colors',
                  eventFilt===f.val
                    ? 'bg-moss-600/20 border border-moss-600/40 text-moss-300'
                    : 'border border-transparent text-muted hover:text-secondary'
                )}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        {/* Timeline */}
        <div className="divide-y divide-white/[0.03]">
          {isLoading ? (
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
            <div className="flex flex-col items-center gap-3 py-16 text-muted">
              <ClipboardList className="h-8 w-8 opacity-40" />
              <p className="text-sm">No audit events found</p>
            </div>
          ) : events.map((event, i) => (
            <EventRow
              key={`${event.event_type}-${event.created_at}-${i}`}
              event={event}
              onClick={() => navigate(`/taxpayers/${event.taxpayer_id}`)}
            />
          ))}
        </div>

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between border-t border-white/5 px-5 py-3">
            <span className="text-xs text-muted">
              Page {page+1} of {totalPages} · {total.toLocaleString()} total events
            </span>
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" disabled={page===0} onClick={()=>setPage(p=>p-1)}>
                ← Prev
              </Button>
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
