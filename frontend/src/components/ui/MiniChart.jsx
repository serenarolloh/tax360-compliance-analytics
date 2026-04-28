import { useMemo } from 'react'
import clsx from 'clsx'

// ── Colour helpers ────────────────────────────────────────────
const RISK_COLOR = (s) => {
  if (s >= 0.8) return '#e03b3b'
  if (s >= 0.6) return '#e07c3b'
  if (s >= 0.4) return '#d4a017'
  if (s >= 0.2) return '#5a8a3c'
  return '#6b7280'
}

// ── Sparkline ─────────────────────────────────────────────────
/**
 * Sparkline — thin polyline trend chart
 * @param {number[]} data   - array of values
 * @param {number}   width
 * @param {number}   height
 * @param {string}   color  - stroke colour
 * @param {boolean}  area   - fill under the line
 */
export function Sparkline({ data = [], width = 120, height = 32, color = '#5a8a3c', area = false, className }) {
  const points = useMemo(() => {
    if (data.length < 2) return { line: '', area: '' }
    const min = Math.min(...data)
    const max = Math.max(...data)
    const range = max - min || 1
    const pad = 2
    const coords = data.map((v, i) => ({
      x: pad + (i / (data.length - 1)) * (width - pad * 2),
      y: pad + (1 - (v - min) / range) * (height - pad * 2),
    }))
    const line = coords.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
    const areaPath = line +
      ` L${coords[coords.length - 1].x.toFixed(1)},${height} L${coords[0].x.toFixed(1)},${height} Z`
    return { line, area: areaPath }
  }, [data, width, height])

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      className={className}
      style={{ overflow: 'visible' }}
    >
      {area && (
        <path d={points.area} fill={color} fillOpacity={0.12} stroke="none" />
      )}
      <path d={points.line} fill="none" stroke={color} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

// ── MiniBarChart ──────────────────────────────────────────────
/**
 * @param {{ label: string, value: number, color?: string }[]} data
 */
export function MiniBarChart({ data = [], width = 200, height = 80, className }) {
  const max = Math.max(...data.map(d => d.value), 1)
  const barW = Math.max(4, (width / data.length) - 3)

  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} className={className}>
      {data.map((d, i) => {
        const bh = Math.max(2, (d.value / max) * (height - 16))
        const x = i * (width / data.length) + (width / data.length - barW) / 2
        const y = height - 14 - bh
        return (
          <g key={i}>
            <rect x={x} y={y} width={barW} height={bh} rx="2" fill={d.color || '#5a8a3c'} fillOpacity={0.85} />
            <text
              x={x + barW / 2}
              y={height - 2}
              textAnchor="middle"
              fontSize="8"
              fill="rgba(255,255,255,0.35)"
              fontFamily="JetBrains Mono, monospace"
            >
              {d.label}
            </text>
          </g>
        )
      })}
    </svg>
  )
}

// ── DonutGauge ────────────────────────────────────────────────
/**
 * Circular gauge — shows a 0–1 value as an arc
 * @param {number}  value   - 0..1
 * @param {number}  size
 * @param {string}  color
 * @param {string}  label
 * @param {string}  sublabel
 */
export function DonutGauge({ value = 0, size = 96, color, label, sublabel, className }) {
  const c = size / 2
  const r = (size - 10) / 2
  const circumference = 2 * Math.PI * r
  const pct = Math.min(1, Math.max(0, value))
  const strokeDash = pct * circumference
  const resolvedColor = color || RISK_COLOR(pct)

  return (
    <div className={clsx('relative inline-flex items-center justify-center', className)} style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} style={{ transform: 'rotate(-90deg)' }}>
        <circle cx={c} cy={c} r={r} fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="7" />
        <circle
          cx={c} cy={c} r={r}
          fill="none"
          stroke={resolvedColor}
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={`${strokeDash} ${circumference}`}
          style={{ transition: 'stroke-dasharray 0.6s ease' }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        {label && <span className="font-mono text-xs font-medium leading-none" style={{ color: resolvedColor }}>{label}</span>}
        {sublabel && <span className="mt-0.5 text-2xs text-muted leading-none">{sublabel}</span>}
      </div>
    </div>
  )
}

// ── ScoreHistoryChart ─────────────────────────────────────────
/**
 * Area chart for score history — SVG with axis hints
 * @param {{ date: string, score: number }[]} data
 */
export function ScoreHistoryChart({ data = [], width = 400, height = 100, className }) {
  const scores = data.map(d => d.score)
  const min = Math.max(0, Math.min(...scores) - 0.05)
  const max = Math.min(1, Math.max(...scores) + 0.05)
  const range = max - min || 0.1
  const padX = 4, padY = 8

  const coords = data.map((d, i) => ({
    x: padX + (i / Math.max(data.length - 1, 1)) * (width - padX * 2),
    y: padY + (1 - (d.score - min) / range) * (height - padY * 2),
    score: d.score,
    date: d.date,
  }))

  const linePath = coords.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
  const areaPath = linePath +
    ` L${coords[coords.length - 1].x.toFixed(1)},${height} L${coords[0].x.toFixed(1)},${height} Z`

  // Color based on last score
  const lastScore = scores[scores.length - 1] ?? 0.5
  const lineColor = RISK_COLOR(lastScore)

  return (
    <svg
      width="100%"
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="none"
      className={className}
    >
      <defs>
        <linearGradient id="sgGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={lineColor} stopOpacity="0.2" />
          <stop offset="100%" stopColor={lineColor} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={areaPath} fill="url(#sgGrad)" stroke="none" />
      <path d={linePath} fill="none" stroke={lineColor} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      {/* Dots on last 2 */}
      {coords.slice(-1).map((p, i) => (
        <circle key={i} cx={p.x} cy={p.y} r="3" fill={lineColor} stroke="rgba(14,22,48,0.8)" strokeWidth="1.5" />
      ))}
    </svg>
  )
}

// ── RiskDistributionBars ──────────────────────────────────────
/**
 * Horizontal stacked bar showing % of taxpayers per risk band
 * @param {{ critical, high, medium, low, none }} counts
 * @param {number} total
 */
export function RiskDistributionBar({ counts = {}, total = 1, className }) {
  const bands = [
    { key: 'critical', label: 'Critical', color: '#e03b3b' },
    { key: 'high',     label: 'High',     color: '#e07c3b' },
    { key: 'medium',   label: 'Medium',   color: '#d4a017' },
    { key: 'low',      label: 'Low',      color: '#5a8a3c' },
    { key: 'none',     label: 'None',     color: '#374151' },
  ]

  return (
    <div className={clsx('space-y-1.5', className)}>
      {/* Stacked bar */}
      <div className="flex h-2 w-full overflow-hidden rounded-full">
        {bands.map(b => {
          const pct = ((counts[b.key] ?? 0) / total) * 100
          return pct > 0 ? (
            <div key={b.key} style={{ width: `${pct}%`, background: b.color }} title={`${b.label}: ${pct.toFixed(1)}%`} />
          ) : null
        })}
      </div>
      {/* Legend */}
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {bands.map(b => {
          const pct = ((counts[b.key] ?? 0) / total) * 100
          return (
            <div key={b.key} className="flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full flex-shrink-0" style={{ background: b.color }} />
              <span className="font-mono text-2xs text-muted">{b.label}</span>
              <span className="font-mono text-2xs text-secondary">{pct.toFixed(1)}%</span>
            </div>
          )
        })}
      </div>
    </div>
  )
}
