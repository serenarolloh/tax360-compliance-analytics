import clsx from 'clsx'

// ── Badge ─────────────────────────────────────────────────────
const badgeVariants = {
  default:  'bg-navy-700/80 text-slate-300 border-white/10',
  success:  'bg-moss-900/60 text-moss-300 border-moss-700/40',
  warning:  'bg-yellow-950/60 text-yellow-300 border-yellow-700/40',
  danger:   'bg-red-950/60 text-red-300 border-red-700/40',
  info:     'bg-blue-950/60 text-blue-300 border-blue-700/40',
  accent:   'bg-moss-600/20 text-moss-300 border-moss-600/40',
}

export function Badge({ children, variant = 'default', className }) {
  return (
    <span className={clsx(
      'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-2xs font-medium',
      badgeVariants[variant],
      className
    )}>
      {children}
    </span>
  )
}

// ── Button ────────────────────────────────────────────────────
const btnVariants = {
  primary:   'btn-primary',
  secondary: 'btn-secondary',
  ghost:     'btn-ghost',
  danger:    'inline-flex items-center gap-2 px-4 py-2 rounded bg-red-700 text-white text-sm font-medium hover:bg-red-600 active:bg-red-800 transition-colors duration-150',
}

export function Button({
  children,
  variant   = 'secondary',
  size      = 'md',
  loading   = false,
  disabled  = false,
  className,
  ...props
}) {
  return (
    <button
      className={clsx(
        btnVariants[variant],
        size === 'sm' && 'px-3 py-1.5 text-xs',
        size === 'lg' && 'px-6 py-3 text-base',
        (loading || disabled) && 'pointer-events-none opacity-60',
        className
      )}
      disabled={disabled || loading}
      {...props}
    >
      {loading && <Spinner size="sm" />}
      {children}
    </button>
  )
}

// ── Spinner ───────────────────────────────────────────────────
export function Spinner({ size = 'md', className }) {
  const s = { sm: 'h-3 w-3', md: 'h-4 w-4', lg: 'h-6 w-6' }[size]
  return (
    <svg
      className={clsx('animate-spin text-current', s, className)}
      xmlns="http://www.w3.org/2000/svg"
      fill="none"
      viewBox="0 0 24 24"
    >
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
    </svg>
  )
}

// ── EmptyState ────────────────────────────────────────────────
export function EmptyState({ icon, title, description, action, className }) {
  return (
    <div className={clsx(
      'flex flex-col items-center justify-center gap-3 py-14 text-center',
      className
    )}>
      {icon && (
        <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-navy-700/50 text-slate-500">
          <span className="[&>svg]:h-6 [&>svg]:w-6">{icon}</span>
        </div>
      )}
      <div>
        <p className="font-medium text-slate-300">{title}</p>
        {description && <p className="mt-1 text-sm text-muted">{description}</p>}
      </div>
      {action && <div className="mt-1">{action}</div>}
    </div>
  )
}

// ── Skeleton ──────────────────────────────────────────────────
export function Skeleton({ className }) {
  return <div className={clsx('skeleton', className)} />
}

export function SkeletonText({ lines = 3, className }) {
  return (
    <div className={clsx('space-y-2', className)}>
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton
          key={i}
          className={clsx('h-3 rounded', i === lines - 1 ? 'w-3/4' : 'w-full')}
        />
      ))}
    </div>
  )
}

// ── Divider ───────────────────────────────────────────────────
export function Divider({ label, className }) {
  if (!label) return <hr className={clsx('border-white/5', className)} />
  return (
    <div className={clsx('flex items-center gap-3', className)}>
      <div className="flex-1 border-t border-white/5" />
      <span className="text-2xs uppercase tracking-widest text-muted">{label}</span>
      <div className="flex-1 border-t border-white/5" />
    </div>
  )
}

// ── Tooltip (simple CSS-based) ────────────────────────────────
export function Tooltip({ children, tip, className }) {
  return (
    <span className={clsx('group relative inline-flex', className)}>
      {children}
      <span className={clsx(
        'pointer-events-none absolute bottom-full left-1/2 mb-1.5 -translate-x-1/2',
        'whitespace-nowrap rounded bg-navy-600 px-2 py-1 text-xs text-slate-200',
        'opacity-0 group-hover:opacity-100 transition-opacity duration-150',
        'border border-white/10'
      )}>
        {tip}
      </span>
    </span>
  )
}
