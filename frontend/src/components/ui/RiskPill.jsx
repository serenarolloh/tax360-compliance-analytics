import clsx from 'clsx'

const LEVELS = {
  critical: {
    label: 'Critical',
    bg:    'bg-red-950/60',
    text:  'text-red-400',
    border:'border-red-800/50',
    dot:   'bg-red-400',
    pulse: true,
  },
  high: {
    label: 'High',
    bg:    'bg-orange-950/60',
    text:  'text-orange-400',
    border:'border-orange-800/50',
    dot:   'bg-orange-400',
    pulse: false,
  },
  medium: {
    label: 'Medium',
    bg:    'bg-yellow-950/50',
    text:  'text-yellow-400',
    border:'border-yellow-800/40',
    dot:   'bg-yellow-400',
    pulse: false,
  },
  low: {
    label: 'Low',
    bg:    'bg-moss-900/50',
    text:  'text-moss-400',
    border:'border-moss-700/40',
    dot:   'bg-moss-400',
    pulse: false,
  },
  none: {
    label: 'None',
    bg:    'bg-navy-700/40',
    text:  'text-slate-400',
    border:'border-slate-700/40',
    dot:   'bg-slate-500',
    pulse: false,
  },
}

/**
 * Converts a numeric risk score (0–1 or 0–100) to a level string.
 */
export function scoreToLevel(score) {
  const s = score > 1 ? score / 100 : score
  if (s >= 0.52) return 'critical'
  if (s >= 0.41) return 'high'
  if (s >= 0.34) return 'medium'
  if (s >= 0.27) return 'low'
  return 'none'
}

/**
 * RiskPill
 * @param {string}  level   - 'critical' | 'high' | 'medium' | 'low' | 'none'
 * @param {number}  score   - optional numeric score to display alongside label
 * @param {string}  size    - 'sm' | 'md' (default md)
 * @param {boolean} showDot - show animated dot (default true)
 */
export function RiskPill({ level, score, size = 'md', showDot = true, className }) {
  const cfg = LEVELS[level] || LEVELS.none

  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 rounded-full border font-medium font-mono',
        cfg.bg, cfg.text, cfg.border,
        size === 'sm'
          ? 'px-2 py-0.5 text-2xs'
          : 'px-2.5 py-1 text-xs',
        className
      )}
    >
      {showDot && (
        <span className="relative flex h-1.5 w-1.5 shrink-0">
          {cfg.pulse && (
            <span className={clsx('absolute inline-flex h-full w-full animate-ping rounded-full opacity-75', cfg.dot)} />
          )}
          <span className={clsx('relative inline-flex h-1.5 w-1.5 rounded-full', cfg.dot)} />
        </span>
      )}
      {cfg.label}
      {score !== undefined && (
        <span className="opacity-70">
          {score > 1 ? score.toFixed(0) : (score * 100).toFixed(0)}
        </span>
      )}
    </span>
  )
}

/**
 * RiskBar — horizontal bar showing score as a filled track
 */
export function RiskBar({ score, className }) {
  const pct   = Math.min(100, Math.max(0, score > 1 ? score : score * 100))
  const level = scoreToLevel(score)
  const colors = {
    critical: '#e03b3b',
    high:     '#e07c3b',
    medium:   '#d4a017',
    low:      '#5a8a3c',
    none:     '#6b7280',
  }
  return (
    <div className={clsx('flex items-center gap-2', className)}>
      <div className="h-1.5 flex-1 rounded-full bg-navy-700">
        <div
          className="h-full rounded-full transition-all duration-500"
          style={{ width: `${pct}%`, backgroundColor: colors[level] }}
        />
      </div>
      <span className="w-8 text-right font-mono text-2xs text-secondary">
        {pct.toFixed(0)}
      </span>
    </div>
  )
}
