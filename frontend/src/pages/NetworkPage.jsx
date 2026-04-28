import { useState, useEffect, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Network, RefreshCw, ZoomIn, ZoomOut, RotateCcw, AlertTriangle, ChevronRight } from 'lucide-react'
import clsx from 'clsx'
import { PageShell } from '../components/layout/PageShell'
import { RiskPill } from '../components/ui/RiskPill'
import { Badge, Button, Skeleton } from '../components/ui/primitives'
import { useNetworkCentrality } from '../hooks/useQueries'
import { useI18n } from '../lib/i18n'

const BAND_COLOR = {
  CRITICAL: '#e03b3b',
  HIGH:     '#e07c3b',
  MEDIUM:   '#d4a017',
  LOW:      '#5a8a3c',
  NONE:     '#374151',
}
const BAND_FILL_OPACITY = { CRITICAL:0.85, HIGH:0.80, MEDIUM:0.70, LOW:0.60, NONE:0.40 }

// ── Force-directed simulation ─────────────────────────────────
function useForce(nodeCount, edgeList, W, H) {
  const posRef = useRef([])
  const [tick, setTick] = useState(0)

  useEffect(() => {
    if (nodeCount === 0) return
    const angle = (i) => (i / nodeCount) * 2 * Math.PI
    const r0    = Math.min(W, H) * 0.28
    posRef.current = Array.from({ length: nodeCount }, (_, i) => ({
      x:  W / 2 + Math.cos(angle(i)) * r0 + (Math.random()-0.5)*20,
      y:  H / 2 + Math.sin(angle(i)) * r0 + (Math.random()-0.5)*20,
      vx: 0,
      vy: 0,
    }))
    setTick(t => t + 1)
  }, [nodeCount, W, H])

  useEffect(() => {
    if (nodeCount === 0) return
    let frame
    let iter = 0
    const MAX = 90

    function step() {
      if (iter++ > MAX) return
      const p = posRef.current
      const REPEL  = 1800
      const SPRING = 0.04
      const LEN    = Math.min(W, H) * 0.25
      const DAMP   = 0.78
      const GRAV   = 0.006

      for (let i = 0; i < nodeCount; i++) {
        let fx = 0, fy = 0
        // Repulsion
        for (let j = 0; j < nodeCount; j++) {
          if (i === j) continue
          const dx = p[i].x - p[j].x || 0.001
          const dy = p[i].y - p[j].y || 0.001
          const d2 = dx*dx + dy*dy
          const d  = Math.sqrt(d2)
          const f  = REPEL / d2
          fx += (dx/d)*f; fy += (dy/d)*f
        }
        // Spring attraction
        for (const [a,b,w] of edgeList) {
          if (a !== i && b !== i) continue
          const other = a===i ? b : a
          const dx = p[other].x - p[i].x
          const dy = p[other].y - p[i].y
          const d  = Math.sqrt(dx*dx + dy*dy) || 1
          const targetLen = LEN / Math.max(1, w*0.3)
          const stretch = (d - targetLen) * SPRING
          fx += (dx/d)*stretch; fy += (dy/d)*stretch
        }
        // Center gravity
        fx += (W/2 - p[i].x) * GRAV
        fy += (H/2 - p[i].y) * GRAV

        p[i].vx = (p[i].vx + fx) * DAMP
        p[i].vy = (p[i].vy + fy) * DAMP
        p[i].x  = Math.max(30, Math.min(W-30, p[i].x + p[i].vx))
        p[i].y  = Math.max(30, Math.min(H-30, p[i].y + p[i].vy))
      }
      setTick(t => t+1)
      frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [nodeCount, edgeList, W, H])

  return posRef.current
}

// ── Graph canvas ──────────────────────────────────────────────
function NetworkGraph({ nodes, edges, selected, onSelect, W = 700, H = 460 }) {
  const pos = useForce(nodes.length, edges.map(e => [e.source, e.target, e.weight]), W, H)
  const maxCen = Math.max(...nodes.map(n => n.centrality_score), 1)

  if (!pos.length || pos.length !== nodes.length) {
    return <div className="flex h-full items-center justify-center"><div className="h-12 w-12 animate-spin rounded-full border-2 border-moss-500/30 border-t-moss-400" /></div>
  }

  return (
    <svg
      width="100%"
      viewBox={`0 0 ${W} ${H}`}
      className="w-full cursor-crosshair"
      style={{ height: H }}
    >
      <defs>
        <marker id="arrowhead" markerWidth="6" markerHeight="4" refX="5" refY="2" orient="auto">
          <polygon points="0 0, 6 2, 0 4" fill="rgba(255,255,255,0.15)" />
        </marker>
      </defs>

      {/* Edges */}
      {edges.map((e, i) => {
        const a = pos[e.source], b = pos[e.target]
        if (!a || !b) return null
        const isCritical = nodes[e.source]?.risk_band==='CRITICAL' && nodes[e.target]?.risk_band==='CRITICAL'
        return (
          <line
            key={i}
            x1={a.x} y1={a.y} x2={b.x} y2={b.y}
            stroke={isCritical ? 'rgba(224,59,59,0.35)' : 'rgba(255,255,255,0.07)'}
            strokeWidth={Math.min(3, e.weight * 0.5 + 0.5)}
            markerEnd={isCritical ? 'url(#arrowhead)' : undefined}
            strokeDasharray={isCritical ? '4 2' : undefined}
          />
        )
      })}

      {/* Nodes */}
      {nodes.map((node, i) => {
        const p = pos[i]
        if (!p) return null
        const r = 6 + (node.centrality_score / maxCen) * 14
        const color = BAND_COLOR[node.risk_band] || BAND_COLOR.NONE
        const opacity = BAND_FILL_OPACITY[node.risk_band] || 0.5
        const isSel = selected === i
        const isHighCen = node.centrality_score > maxCen * 0.6

        return (
          <g key={i} onClick={() => onSelect(isSel ? null : i)} className="cursor-pointer">
            {isSel && (
              <circle cx={p.x} cy={p.y} r={r+6} fill="none" stroke={color} strokeWidth={1.5} strokeOpacity={0.5} />
            )}
            <circle
              cx={p.x} cy={p.y} r={r}
              fill={color}
              fillOpacity={opacity}
              stroke={isSel ? color : 'rgba(255,255,255,0.15)'}
              strokeWidth={isSel ? 2 : 0.5}
            />
            {isHighCen && (
              <text
                x={p.x} y={p.y - r - 4}
                textAnchor="middle"
                fontSize={9}
                fill="rgba(255,255,255,0.7)"
                fontFamily="monospace"
              >
                {node.taxpayer_id.slice(-5)}
              </text>
            )}
          </g>
        )
      })}
    </svg>
  )
}

// ── Page ──────────────────────────────────────────────────────
export default function NetworkPage() {
  const navigate  = useNavigate()
  const { t }     = useI18n()
  const [selected, setSelected] = useState(null)
  const [bandFilt, setBandFilt] = useState('all')

  const { data:rawNodes, isLoading, refetch } = useNetworkCentrality()

  const nodes = (rawNodes ?? []).filter(n =>
    bandFilt === 'all' || n.risk_band === bandFilt
  )

  // Compute edges client-side from shared violation categories
  const edges = []
  for (let i = 0; i < nodes.length && edges.length < 120; i++) {
    for (let j = i+1; j < nodes.length && edges.length < 120; j++) {
      const shared = (nodes[i].violation_categories||[]).filter(c =>
        (nodes[j].violation_categories||[]).includes(c)
      )
      if (shared.length >= 2) {
        edges.push({ source:i, target:j, weight:shared.length, shared })
      }
    }
  }

  const criticalEdges = edges.filter(e => nodes[e.source]?.risk_band==='CRITICAL' && nodes[e.target]?.risk_band==='CRITICAL')
  const selectedNode  = selected !== null ? nodes[selected] : null
  const maxCentrality = Math.max(...(rawNodes??[]).map(n=>n.centrality_score), 1)

  const BANDS = ['all','CRITICAL','HIGH','MEDIUM']

  return (
    <PageShell
      title="Network Centrality"
      subtitle={t('networkSub')}
      breadcrumbs={[{label:'Dashboard',href:'/dashboard'},{label:'Network'}]}
      actions={
        <Button size="sm" variant="secondary" onClick={refetch}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </Button>
      }
    >
      {/* Stats row */}
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label:'High-Risk Entities',    value:(rawNodes??[]).length,                   color:'text-slate-200' },
          { label:'Suspicious Connections',value:edges.length,                             color:'text-orange-400' },
          { label:'Circular Risk Links',   value:criticalEdges.length,                    color:'text-red-400' },
          { label:'Max Centrality Score',  value:maxCentrality > 0 ? maxCentrality : '—', color:'text-amber-400' },
        ].map(s => (
          <div key={s.label} className="rounded-xl border border-white/5 bg-navy-900/60 p-4">
            <div className="text-xs text-muted mb-1">{s.label}</div>
            <div className={clsx('font-mono text-xl font-bold', s.color)}>
              {isLoading ? <div className="h-6 w-16 animate-pulse rounded bg-white/10" /> : s.value}
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Graph panel */}
        <div className="lg:col-span-2 rounded-xl border border-white/5 bg-navy-900/60 overflow-hidden">
          <div className="flex items-center justify-between border-b border-white/5 px-5 py-3">
            <div>
              <div className="flex items-center gap-2">
                <Network className="h-4 w-4 text-moss-400" />
                <h2 className="text-sm font-medium text-slate-200">Trading Partner Network</h2>
              </div>
              <p className="mt-0.5 text-xs text-muted">
                Nodes sized by centrality · Dashed red = potential circular flow · Click to inspect
              </p>
            </div>
            {/* Band filter */}
            <div className="flex gap-1">
              {BANDS.map(b => (
                <button
                  key={b}
                  onClick={() => { setBandFilt(b); setSelected(null) }}
                  className={clsx(
                    'rounded px-2.5 py-1 font-mono text-2xs transition-colors',
                    bandFilt===b ? 'bg-moss-600/20 border border-moss-600/40 text-moss-300' : 'text-muted hover:text-secondary'
                  )}
                >
                  {b==='all'?'All':b}
                </button>
              ))}
            </div>
          </div>

          <div className="relative">
            {isLoading ? (
              <div className="flex h-[460px] items-center justify-center">
                <div className="h-12 w-12 animate-spin rounded-full border-2 border-moss-500/30 border-t-moss-400" />
              </div>
            ) : nodes.length === 0 ? (
              <div className="flex h-[460px] items-center justify-center">
                <p className="text-sm text-muted">No network data for selected filter</p>
              </div>
            ) : (
              <NetworkGraph
                nodes={nodes}
                edges={edges}
                selected={selected}
                onSelect={setSelected}
                W={700}
                H={460}
              />
            )}
          </div>

          {/* Legend */}
          <div className="border-t border-white/5 px-5 py-3 flex flex-wrap gap-4 text-2xs">
            {Object.entries(BAND_COLOR).slice(0,4).map(([band,color]) => (
              <span key={band} className="flex items-center gap-1.5">
                <span className="h-3 w-3 rounded-full" style={{background:color,opacity:BAND_FILL_OPACITY[band]}} />
                {band}
              </span>
            ))}
            <span className="flex items-center gap-1.5">
              <span className="inline-block w-6 border-t-2 border-dashed border-red-500/60" />
              Circular risk link
            </span>
          </div>
        </div>

        {/* Side panel */}
        <div className="space-y-3">
          {/* Selected node detail */}
          {selectedNode ? (
            <div className="rounded-xl border border-white/8 bg-navy-900/80 p-4 animate-fade-in">
              <h3 className="mb-3 text-xs font-medium uppercase tracking-widest text-muted">Selected Entity</h3>
              <div className="space-y-2">
                <div className="flex items-start gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium text-slate-200 truncate">{selectedNode.name}</p>
                    <p className="font-mono text-xs text-muted">{selectedNode.taxpayer_id}</p>
                  </div>
                  <RiskPill level={selectedNode.risk_band?.toLowerCase()} score={selectedNode.risk_score} size="sm" />
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div><span className="text-muted">Sector</span><br/><Badge variant="default">{selectedNode.sector}</Badge></div>
                  <div><span className="text-muted">Region</span><br/><Badge variant="default">{selectedNode.region}</Badge></div>
                  <div>
                    <span className="text-muted">Centrality</span>
                    <div className="font-mono text-base font-bold text-amber-400">{selectedNode.centrality_score}</div>
                  </div>
                  <div>
                    <span className="text-muted">Risk Score</span>
                    <div className="font-mono text-base font-bold text-slate-200">{(selectedNode.risk_score*100).toFixed(1)}</div>
                  </div>
                </div>
                <div>
                  <span className="text-xs text-muted">Violation categories</span>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {(selectedNode.violation_categories||[]).map(c=>(
                      <Badge key={c} variant="warning" className="text-2xs">{c}</Badge>
                    ))}
                  </div>
                </div>
                <div className="pt-1">
                  <Button size="sm" variant="primary" className="w-full justify-center text-xs" onClick={() => navigate(`/taxpayers/${selectedNode.taxpayer_id}`)}>
                    Open 360° View <ChevronRight className="h-3 w-3" />
                  </Button>
                </div>
              </div>
            </div>
          ) : (
            <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4 text-center">
              <Network className="mx-auto mb-2 h-8 w-8 text-slate-600" />
              <p className="text-xs text-muted">Click a node to inspect the entity</p>
            </div>
          )}

          {/* Top centrality table */}
          <div className="rounded-xl border border-white/5 bg-navy-900/60 overflow-hidden">
            <div className="border-b border-white/5 px-4 py-3">
              <h3 className="text-xs font-medium text-slate-200">Top Network Hubs</h3>
              <p className="mt-0.5 text-2xs text-muted">Entities central to suspicious clusters</p>
            </div>
            <div className="divide-y divide-white/[0.03] max-h-[320px] overflow-y-auto">
              {isLoading ? (
                Array.from({length:6}).map((_,i)=>(
                  <div key={i} className="flex items-center gap-3 px-4 py-3">
                    <Skeleton className="h-4 w-20" /><Skeleton className="h-4 flex-1" />
                  </div>
                ))
              ) : (rawNodes??[]).slice(0,15).map((n, i) => (
                <div
                  key={n.taxpayer_id}
                  className="flex items-center gap-3 px-4 py-2.5 hover:bg-white/[0.02] cursor-pointer transition-colors"
                  onClick={() => {
                    const idx = nodes.findIndex(nd => nd.taxpayer_id === n.taxpayer_id)
                    setSelected(idx >= 0 ? idx : null)
                    setBandFilt('all')
                  }}
                >
                  <span className="font-mono text-2xs text-muted w-4">{i+1}</span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-xs font-medium text-slate-200">{n.name}</div>
                    <div className="font-mono text-2xs text-muted">{n.taxpayer_id}</div>
                  </div>
                  <div className="text-right flex-shrink-0">
                    <div className="font-mono text-xs" style={{color:BAND_COLOR[n.risk_band]||'#94a3b8'}}>
                      {(n.risk_score*100).toFixed(0)}
                    </div>
                    <div className="font-mono text-2xs text-amber-400">C:{n.centrality_score}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Circular fraud alert */}
          {criticalEdges.length > 0 && (
            <div className="rounded-xl border border-red-700/30 bg-red-950/20 p-4">
              <div className="flex items-start gap-2">
                <AlertTriangle className="h-4 w-4 text-red-400 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="text-xs font-medium text-red-300">Circular Flow Pattern Detected</p>
                  <p className="mt-1 text-2xs text-red-400/80">
                    {criticalEdges.length} CRITICAL–CRITICAL connection{criticalEdges.length!==1?'s':''} identified. These entities share multiple violation categories and may be involved in circular invoicing or VAT fraud schemes.
                  </p>
                  <Button size="sm" variant="ghost" className="mt-2 text-red-400 text-2xs" onClick={() => setBandFilt('CRITICAL')}>
                    Show critical links only
                  </Button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </PageShell>
  )
}
