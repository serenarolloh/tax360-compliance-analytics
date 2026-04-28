import clsx from 'clsx'

/**
 * StatCard
 * @param {string}  label       - metric label
 * @param {string|number} value - primary value
 * @param {string}  subtext     - secondary info (e.g. "vs last month")
 * @param {number}  delta       - percent change (positive = up)
 * @param {React.ReactNode} icon
 * @param {string}  accent      - 'green' | 'red' | 'amber' | 'blue' | 'default'
 * @param {boolean} loading     - show skeleton
 */
export function StatCard({
  label,
  value,
  subtext,
  delta,
  icon,
  accent = 'default',
  loading = false,
  className,
}) {
  const accentMap = {
    green:   'border-moss-600/30 bg-moss-900/20',
    red:     'border-red-700/30 bg-red-950/20',
    amber:   'border-yellow-700/30 bg-yellow-950/20',
    blue:    'border-blue-700/30 bg-blue-950/20',
    default: 'border-white/5 bg-navy-800/40',
  }
  const iconAccent = {
    green:   'text-moss-400 bg-moss-900/50',
    red:     'text-red-400 bg-red-950/50',
    amber:   'text-yellow-400 bg-yellow-950/50',
    blue:    'text-blue-400 bg-blue-950/50',
    default: 'text-slate-400 bg-navy-700/50',
  }

  return (
    <div
      className={clsx(
        'rounded-lg border p-4 transition-all duration-200',
        'hover:border-white/10 hover:bg-navy-800/60',
        accentMap[accent],
        className
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="mb-1 text-xs font-medium uppercase tracking-widest text-muted">
            {label}
          </p>
          {loading ? (
            <div className="skeleton mt-2 h-7 w-24 rounded" />
          ) : (
            <p className="font-display text-2xl font-normal text-slate-100 leading-tight">
              {value ?? '—'}
            </p>
          )}
          {!loading && (subtext || delta !== undefined) && (
            <div className="mt-1.5 flex items-center gap-2">
              {delta !== undefined && (
                <span
                  className={clsx(
                    'inline-flex items-center gap-0.5 font-mono text-2xs',
                    delta >= 0 ? 'text-moss-400' : 'text-red-400'
                  )}
                >
                  {delta >= 0 ? '↑' : '↓'} {Math.abs(delta).toFixed(1)}%
                </span>
              )}
              {subtext && (
                <span className="text-xs text-muted">{subtext}</span>
              )}
            </div>
          )}
        </div>
        {icon && (
          <div className={clsx(
            'flex h-9 w-9 shrink-0 items-center justify-center rounded-md',
            iconAccent[accent]
          )}>
            <span className="[&>svg]:h-4 [&>svg]:w-4">{icon}</span>
          </div>
        )}
      </div>
    </div>
  )
}
