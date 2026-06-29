/*
 * NetworkPage.jsx — Trading Partner Network / Network Centrality Analysis
 *
 * This page visualises the hidden relationships between high-risk taxpayers.
 * The idea comes from graph theory applied to tax fraud detection:
 * if multiple businesses share the same compliance violations (e.g. all are
 * under-declaring VAT and all have eTIMS invoice gaps), it may not be a
 * coincidence — they could be part of the same fraud network.
 *
 * What the page shows:
 *   - A force-directed graph where each circle (node) is a taxpayer and
 *     each line (edge) connects two taxpayers that share 2 or more
 *     violation categories.
 *   - Node size reflects how central that taxpayer is to suspicious clusters
 *     (centrality_score — larger = more connected = higher network risk).
 *   - Red dashed lines highlight connections between two CRITICAL-band entities,
 *     which may indicate circular invoicing / VAT fraud.
 *   - A side panel with the top network hubs and entity detail on click.
 *
 * In the KRA context, network analysis is particularly relevant for detecting:
 *   - Circular VAT invoicing (A invoices B, B invoices C, C invoices A —
 *     creating fictitious input tax claims with no real economic activity)
 *   - Related-party underpricing (connected businesses transacting below
 *     market value to shift taxable income)
 *   - Shell company chains used to layer and obscure beneficial ownership
 */

import { useState, useEffect, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Network, RefreshCw, ZoomIn, ZoomOut, RotateCcw, AlertTriangle, ChevronRight } from 'lucide-react'
import clsx from 'clsx'
import { PageShell } from '../components/layout/PageShell'
import { RiskPill } from '../components/ui/RiskPill'
import { Badge, Button, Skeleton } from '../components/ui/primitives'
import { useNetworkCentrality } from '../hooks/useQueries'
import { useI18n } from '../lib/i18n'

/* Colour map — each risk band gets its own colour so nodes are immediately
 * recognisable by severity without needing to read a label */
const BAND_COLOR = {
  CRITICAL: '#e03b3b',  // Red — needs immediate action
  HIGH:     '#e07c3b',  // Orange — needs desk review
  MEDIUM:   '#d4a017',  // Amber — should receive a compliance notification
  LOW:      '#5a8a3c',  // Green — within acceptable limits
  NONE:     '#374151',  // Dark grey — unscored or clean
}

/* Opacity per band — CRITICAL nodes are rendered more solidly (0.85)
 * so they stand out visually against lower-risk nodes */
const BAND_FILL_OPACITY = { CRITICAL:0.85, HIGH:0.80, MEDIUM:0.70, LOW:0.60, NONE:0.40 }

/* ─────────────────────────────────────────────────────────────────────────────
 * useForce — custom hook that runs a force-directed graph simulation
 *
 * A force-directed graph is a physics-based layout algorithm. It treats nodes
 * as electrically-charged particles (they repel each other) and edges as
 * springs (they pull connected nodes together). Running the simulation for
 * ~90 animation frames produces a stable layout where:
 *   - Connected nodes cluster together (making fraud networks visually obvious)
 *   - Disconnected nodes spread apart (reducing visual clutter)
 *   - The centre-of-gravity force keeps everything visible on screen
 *
 * This approach is standard in financial crime network analysis — the same
 * technique is used by tools like Palantir Gotham and i2 Analyst's Notebook.
 *
 * Parameters:
 *   nodeCount — total number of taxpayer nodes in the current filtered set
 *   edgeList  — array of [source, target, weight] tuples; weight = number of
 *               shared violation categories between the two taxpayers
 *   W, H      — width and height of the SVG canvas in pixels
 *
 * Returns:
 *   posRef.current — an array of {x, y, vx, vy} objects, one per node,
 *                    updated each animation frame
 * ─────────────────────────────────────────────────────────────────────────────
 */
function useForce(nodeCount, edgeList, W, H) {
  // posRef holds node positions between renders without triggering re-renders itself
  const posRef = useRef([])
  // tick is a counter that forces React to re-render the SVG each animation frame
  const [tick, setTick] = useState(0)

  /* Initialise node positions when the node count or canvas size changes.
   * Nodes start evenly spaced on a circle to avoid degenerate initial states
   * (if all nodes started at the same point, forces would be undefined). */
  useEffect(() => {
    if (nodeCount === 0) return
    const angle = (i) => (i / nodeCount) * 2 * Math.PI
    // Initial radius — 28% of the shorter canvas dimension
    const r0    = Math.min(W, H) * 0.28
    posRef.current = Array.from({ length: nodeCount }, (_, i) => ({
      x:  W / 2 + Math.cos(angle(i)) * r0 + (Math.random()-0.5)*20, // Slight jitter so nodes
      y:  H / 2 + Math.sin(angle(i)) * r0 + (Math.random()-0.5)*20, // don't stack perfectly
      vx: 0, // Velocity x — starts at rest
      vy: 0, // Velocity y — starts at rest
    }))
    setTick(t => t + 1)
  }, [nodeCount, W, H])

  /* Run the simulation loop — up to 90 frames (about 1.5 seconds at 60 fps).
   * After 90 iterations the layout has stabilised and we stop to save CPU. */
  useEffect(() => {
    if (nodeCount === 0) return
    let frame
    let iter = 0
    const MAX = 90 // Maximum number of simulation steps

    function step() {
      if (iter++ > MAX) return // Stop once the layout has settled
      const p = posRef.current

      // Simulation constants — tuned to produce readable layouts for ~30–100 nodes
      const REPEL  = 1800   // How strongly nodes push each other away (like magnets)
      const SPRING = 0.04   // How strongly edges pull connected nodes together
      const LEN    = Math.min(W, H) * 0.25 // Natural resting length of each edge
      const DAMP   = 0.78   // Damping factor — slows velocity over time so nodes settle
      const GRAV   = 0.006  // Weak gravity pulling all nodes towards the canvas centre

      for (let i = 0; i < nodeCount; i++) {
        let fx = 0, fy = 0 // Net force on node i this frame

        // FORCE 1: Repulsion — every pair of nodes pushes each other apart.
        // Force magnitude = REPEL / distance² (inverse-square law, like electricity).
        // This stops nodes from piling on top of each other.
        for (let j = 0; j < nodeCount; j++) {
          if (i === j) continue
          const dx = p[i].x - p[j].x || 0.001 // Small epsilon to avoid division by zero
          const dy = p[i].y - p[j].y || 0.001
          const d2 = dx*dx + dy*dy
          const d  = Math.sqrt(d2)
          const f  = REPEL / d2
          fx += (dx/d)*f; fy += (dy/d)*f
        }

        // FORCE 2: Spring attraction — edges act like springs.
        // If two nodes share violation categories, they are pulled towards each other.
        // Edges with higher weight (more shared categories) have shorter natural length,
        // pulling highly-connected fraud partners closer together in the layout.
        for (const [a,b,w] of edgeList) {
          if (a !== i && b !== i) continue
          const other = a===i ? b : a
          const dx = p[other].x - p[i].x
          const dy = p[other].y - p[i].y
          const d  = Math.sqrt(dx*dx + dy*dy) || 1
          const targetLen = LEN / Math.max(1, w*0.3) // Stronger connections = shorter rest length
          const stretch = (d - targetLen) * SPRING    // Hooke's Law: F = k * extension
          fx += (dx/d)*stretch; fy += (dy/d)*stretch
        }

        // FORCE 3: Centre gravity — a weak pull towards the middle of the canvas.
        // Without this, nodes can drift off screen if they have no edges.
        fx += (W/2 - p[i].x) * GRAV
        fy += (H/2 - p[i].y) * GRAV

        // Apply forces: update velocity (with damping) then update position.
        // Clamp positions to [30, W-30] and [30, H-30] so nodes stay on screen.
        p[i].vx = (p[i].vx + fx) * DAMP
        p[i].vy = (p[i].vy + fy) * DAMP
        p[i].x  = Math.max(30, Math.min(W-30, p[i].x + p[i].vx))
        p[i].y  = Math.max(30, Math.min(H-30, p[i].y + p[i].vy))
      }

      // Trigger a React re-render so the SVG reflects the updated positions
      setTick(t => t+1)
      frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame) // Clean up when the component unmounts
  }, [nodeCount, edgeList, W, H])

  return posRef.current
}

/* ─────────────────────────────────────────────────────────────────────────────
 * NetworkGraph — the SVG canvas that renders nodes and edges
 *
 * This component renders the actual visual graph inside an <svg> element.
 * It delegates layout computation to the useForce hook above and uses
 * the resulting positions to draw circles (nodes) and lines (edges).
 *
 * Node rendering:
 *   - Each taxpayer is a circle. Radius = 6 + (centrality_score / maxCen) * 14
 *     so the highest-centrality taxpayer has radius 20 and the lowest has radius 6.
 *   - Circle colour = risk band colour (red for CRITICAL, green for LOW, etc.)
 *   - High-centrality nodes (top 40% by score) also display their KRA PIN as a
 *     small text label so analysts can identify them without clicking.
 *   - Clicking a node selects it and shows detail in the side panel.
 *
 * Edge rendering:
 *   - A line is drawn between two taxpayers if they share ≥2 violation categories.
 *   - Line thickness scales with the number of shared violations (weight).
 *   - If BOTH endpoints are CRITICAL band: the line is rendered red and dashed,
 *     with an arrowhead. This is the "Circular Risk Link" — a potential indicator
 *     of VAT carousel fraud or circular invoicing between two confirmed high-risk
 *     entities.
 *   - All other edges are rendered as faint white lines (barely visible) to
 *     avoid cluttering the graph for lower-risk connections.
 * ─────────────────────────────────────────────────────────────────────────────
 */
function NetworkGraph({ nodes, edges, selected, onSelect, W = 700, H = 460 }) {
  // Run the force simulation and get the current node positions
  const pos = useForce(nodes.length, edges.map(e => [e.source, e.target, e.weight]), W, H)

  // The highest centrality score in this dataset, used to normalise node sizes
  const maxCen = Math.max(...nodes.map(n => n.centrality_score), 1)

  // Wait until the simulation has initialised positions for all nodes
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
        {/* Arrowhead marker — used on critical-risk edges to show direction
            of potential circular money / invoice flow */}
        <marker id="arrowhead" markerWidth="6" markerHeight="4" refX="5" refY="2" orient="auto">
          <polygon points="0 0, 6 2, 0 4" fill="rgba(255,255,255,0.15)" />
        </marker>
      </defs>

      {/* ── EDGES (drawn first so they appear behind nodes) ── */}
      {edges.map((e, i) => {
        const a = pos[e.source], b = pos[e.target]
        if (!a || !b) return null

        // Check whether BOTH endpoints are CRITICAL risk band.
        // If so, this connection is flagged as a potential circular fraud link.
        const isCritical = nodes[e.source]?.risk_band==='CRITICAL' && nodes[e.target]?.risk_band==='CRITICAL'

        return (
          <line
            key={i}
            x1={a.x} y1={a.y} x2={b.x} y2={b.y}
            // Critical edges = red; all other edges = barely-visible white
            stroke={isCritical ? 'rgba(224,59,59,0.35)' : 'rgba(255,255,255,0.07)'}
            // Thicker lines = more shared violation categories (stronger connection)
            strokeWidth={Math.min(3, e.weight * 0.5 + 0.5)}
            // Add an arrowhead to critical edges only
            markerEnd={isCritical ? 'url(#arrowhead)' : undefined}
            // Dashed stroke on critical edges — the "dashed red line" visible in the legend
            strokeDasharray={isCritical ? '4 2' : undefined}
          />
        )
      })}

      {/* ── NODES (drawn on top of edges) ── */}
      {nodes.map((node, i) => {
        const p = pos[i]
        if (!p) return null

        // Node radius scales linearly with the taxpayer's centrality score.
        // A radius of 20 = the most central entity in the current dataset.
        // A radius of 6  = the least central entity (minimum size for clickability).
        const r = 6 + (node.centrality_score / maxCen) * 14

        const color   = BAND_COLOR[node.risk_band] || BAND_COLOR.NONE
        const opacity = BAND_FILL_OPACITY[node.risk_band] || 0.5
        const isSel   = selected === i

        // Show a label for the top 40% most central nodes
        // (showing all labels would clutter the graph)
        const isHighCen = node.centrality_score > maxCen * 0.6

        return (
          <g key={i} onClick={() => onSelect(isSel ? null : i)} className="cursor-pointer">
            {/* Selection ring — a larger circle outline shown when the node is selected */}
            {isSel && (
              <circle cx={p.x} cy={p.y} r={r+6} fill="none" stroke={color} strokeWidth={1.5} strokeOpacity={0.5} />
            )}
            {/* The node circle itself — coloured by risk band, sized by centrality */}
            <circle
              cx={p.x} cy={p.y} r={r}
              fill={color}
              fillOpacity={opacity}
              // Selected nodes get a stronger border so they stand out
              stroke={isSel ? color : 'rgba(255,255,255,0.15)'}
              strokeWidth={isSel ? 2 : 0.5}
            />
            {/* Label: show the last 5 characters of the KRA PIN for high-centrality nodes.
                This makes the most suspicious entities identifiable at a glance. */}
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

/* ─────────────────────────────────────────────────────────────────────────────
 * NetworkPage — the root component for the Network Centrality page
 *
 * Data flow:
 *   1. useNetworkCentrality() fetches all high-risk taxpayers with their
 *      centrality scores and violation category lists from the backend.
 *   2. Edges are computed client-side: two nodes are connected if they share
 *      ≥2 violation categories. (The threshold of 2 filters out coincidental
 *      single-category overlaps.)
 *   3. A cap of 120 edges is applied to keep the graph readable.
 *   4. The user can filter to show only CRITICAL / HIGH / MEDIUM nodes
 *      using the band filter buttons.
 * ─────────────────────────────────────────────────────────────────────────────
 */
export default function NetworkPage() {
  const navigate  = useNavigate()
  const { t }     = useI18n()

  // selected: index of the currently clicked node (null = none selected)
  const [selected, setSelected] = useState(null)
  // bandFilt: which risk band to show in the graph ('all' shows everyone)
  const [bandFilt, setBandFilt] = useState('all')

  // Fetch taxpayer nodes with centrality scores from the backend
  const { data:rawNodes, isLoading, refetch } = useNetworkCentrality()

  // Apply the band filter — if 'all' is selected, show every node
  const nodes = (rawNodes ?? []).filter(n =>
    bandFilt === 'all' || n.risk_band === bandFilt
  )

  /* Compute edges client-side by comparing violation category lists.
   * Two taxpayers are connected if they share at least 2 violation categories.
   * "Shared violations" is a proxy for shared non-compliance behaviour —
   * e.g. both under-declare VAT AND both have missing eTIMS records.
   *
   * We cap at 120 edges because the force simulation and SVG rendering
   * become slow with more connections than a human can meaningfully read. */
  const edges = []
  for (let i = 0; i < nodes.length && edges.length < 120; i++) {
    for (let j = i+1; j < nodes.length && edges.length < 120; j++) {
      const shared = (nodes[i].violation_categories||[]).filter(c =>
        (nodes[j].violation_categories||[]).includes(c)
      )
      // Only create an edge if they share 2 or more categories (reduces noise)
      if (shared.length >= 2) {
        edges.push({ source:i, target:j, weight:shared.length, shared })
      }
    }
  }

  // Count of CRITICAL–CRITICAL edges — used to trigger the circular fraud alert
  const criticalEdges = edges.filter(e => nodes[e.source]?.risk_band==='CRITICAL' && nodes[e.target]?.risk_band==='CRITICAL')
  const selectedNode  = selected !== null ? nodes[selected] : null
  const maxCentrality = Math.max(...(rawNodes??[]).map(n=>n.centrality_score), 1)

  // Band options for the filter buttons above the graph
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
      {/* ── Summary stat cards ──────────────────────────────────────────────────
          Four quick numbers at the top so an analyst can gauge the size of
          the network at a glance before reading the graph in detail. */}
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          // Total number of high-risk taxpayers included in this network view
          { label:'High-Risk Entities',    value:(rawNodes??[]).length,                   color:'text-slate-200' },
          // Total edges = pairs of taxpayers sharing 2+ violation categories
          { label:'Suspicious Connections',value:edges.length,                             color:'text-orange-400' },
          // CRITICAL–CRITICAL edges — the most alarming subset (potential circular fraud)
          { label:'Circular Risk Links',   value:criticalEdges.length,                    color:'text-red-400' },
          // The highest centrality score in the current dataset
          // A score of 5 means a taxpayer is connected to 5 other suspicious entities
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
        {/* ── Left panel (2/3 width): The force-directed graph canvas ──────────
            This is the main visual. Nodes = taxpayers. Edges = shared violations.
            Red dashed lines = CRITICAL–CRITICAL connections (circular risk links). */}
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

            {/* Band filter buttons — narrows the graph to a specific risk level.
                Useful for isolating CRITICAL entities to see their interconnections. */}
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
              // Loading spinner while the API fetches network data
              <div className="flex h-[460px] items-center justify-center">
                <div className="h-12 w-12 animate-spin rounded-full border-2 border-moss-500/30 border-t-moss-400" />
              </div>
            ) : nodes.length === 0 ? (
              // Empty state if the filter returns no nodes
              <div className="flex h-[460px] items-center justify-center">
                <p className="text-sm text-muted">No network data for selected filter</p>
              </div>
            ) : (
              // The actual SVG graph — passes nodes, edges, and selection state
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

          {/* Graph legend — explains what colours and line styles mean */}
          <div className="border-t border-white/5 px-5 py-3 flex flex-wrap gap-4 text-2xs">
            {Object.entries(BAND_COLOR).slice(0,4).map(([band,color]) => (
              <span key={band} className="flex items-center gap-1.5">
                <span className="h-3 w-3 rounded-full" style={{background:color,opacity:BAND_FILL_OPACITY[band]}} />
                {band}
              </span>
            ))}
            {/* Dashed line legend item — explains the red dashed CRITICAL–CRITICAL edges */}
            <span className="flex items-center gap-1.5">
              <span className="inline-block w-6 border-t-2 border-dashed border-red-500/60" />
              Circular risk link
            </span>
          </div>
        </div>

        {/* ── Right panel (1/3 width): Entity detail + Top Network Hubs list ── */}
        <div className="space-y-3">

          {/* Entity detail panel — shows when a node is clicked in the graph.
              Displays the selected taxpayer's name, KRA PIN, sector, region,
              centrality score, CRS, and all their violation categories.
              Also provides a link to the full 360° profile for that taxpayer. */}
          {selectedNode ? (
            <div className="rounded-xl border border-white/8 bg-navy-900/80 p-4 animate-fade-in">
              <h3 className="mb-3 text-xs font-medium uppercase tracking-widest text-muted">Selected Entity</h3>
              <div className="space-y-2">
                <div className="flex items-start gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium text-slate-200 truncate">{selectedNode.name}</p>
                    {/* KRA PIN — the unique tax registration number for this entity */}
                    <p className="font-mono text-xs text-muted">{selectedNode.taxpayer_id}</p>
                  </div>
                  {/* Risk pill showing band and score */}
                  <RiskPill level={selectedNode.risk_band?.toLowerCase()} score={selectedNode.risk_score} size="sm" />
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div><span className="text-muted">Sector</span><br/><Badge variant="default">{selectedNode.sector}</Badge></div>
                  <div><span className="text-muted">Region</span><br/><Badge variant="default">{selectedNode.region}</Badge></div>
                  <div>
                    <span className="text-muted">Centrality</span>
                    {/* Centrality score: how many suspicious connections this entity has.
                        A high score means this taxpayer is a "hub" in the fraud network. */}
                    <div className="font-mono text-base font-bold text-amber-400">{selectedNode.centrality_score}</div>
                  </div>
                  <div>
                    <span className="text-muted">Risk Score</span>
                    {/* CRS as a percentage (e.g. 0.74 → "74.0") */}
                    <div className="font-mono text-base font-bold text-slate-200">{(selectedNode.risk_score*100).toFixed(1)}</div>
                  </div>
                </div>
                <div>
                  <span className="text-xs text-muted">Violation categories</span>
                  {/* The specific compliance failure categories detected for this entity.
                      e.g. "vat_underreporting", "late_filing", "etims_gap" */}
                  <div className="mt-1 flex flex-wrap gap-1">
                    {(selectedNode.violation_categories||[]).map(c=>(
                      <Badge key={c} variant="warning" className="text-2xs">{c}</Badge>
                    ))}
                  </div>
                </div>
                <div className="pt-1">
                  {/* Navigate to the full 360° taxpayer profile for deeper investigation */}
                  <Button size="sm" variant="primary" className="w-full justify-center text-xs" onClick={() => navigate(`/taxpayers/${selectedNode.taxpayer_id}`)}>
                    Open 360° View <ChevronRight className="h-3 w-3" />
                  </Button>
                </div>
              </div>
            </div>
          ) : (
            // Placeholder shown when no node has been selected yet
            <div className="rounded-xl border border-white/5 bg-navy-900/60 p-4 text-center">
              <Network className="mx-auto mb-2 h-8 w-8 text-slate-600" />
              <p className="text-xs text-muted">Click a node to inspect the entity</p>
            </div>
          )}

          {/* ── Top Network Hubs list ──────────────────────────────────────────
              This ranked list shows the 15 most central taxpayers in the full
              dataset (unaffected by the band filter).
              "C:" = centrality score — how many suspicious connections they have.
              The number to the right of their name is their CRS (coloured by band).
              Clicking a name in this list selects that node in the graph,
              automatically switching to "All" filter so the node is visible. */}
          <div className="rounded-xl border border-white/5 bg-navy-900/60 overflow-hidden">
            <div className="border-b border-white/5 px-4 py-3">
              <h3 className="text-xs font-medium text-slate-200">Top Network Hubs</h3>
              <p className="mt-0.5 text-2xs text-muted">Entities central to suspicious clusters</p>
            </div>
            <div className="divide-y divide-white/[0.03] max-h-[320px] overflow-y-auto">
              {isLoading ? (
                // Skeleton placeholders while loading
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
                    // Click: find this taxpayer in the current filtered node list
                    // and select them. Switch to "all" filter if they're not visible.
                    const idx = nodes.findIndex(nd => nd.taxpayer_id === n.taxpayer_id)
                    setSelected(idx >= 0 ? idx : null)
                    setBandFilt('all')
                  }}
                >
                  {/* Rank number in the hub list */}
                  <span className="font-mono text-2xs text-muted w-4">{i+1}</span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-xs font-medium text-slate-200">{n.name}</div>
                    {/* KRA PIN */}
                    <div className="font-mono text-2xs text-muted">{n.taxpayer_id}</div>
                  </div>
                  <div className="text-right flex-shrink-0">
                    {/* CRS displayed as a whole number, coloured by risk band */}
                    <div className="font-mono text-xs" style={{color:BAND_COLOR[n.risk_band]||'#94a3b8'}}>
                      {(n.risk_score*100).toFixed(0)}
                    </div>
                    {/* Centrality score — prefixed "C:" as shorthand */}
                    <div className="font-mono text-2xs text-amber-400">C:{n.centrality_score}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* ── Circular Flow Pattern Alert ────────────────────────────────────
              This alert appears only when there are edges between two CRITICAL
              entities — the highest-priority fraud signal in the network.
              "Circular flow" refers to VAT carousel fraud: a scheme where
              businesses invoice each other in a loop (A → B → C → A) to
              generate false input-tax credits, effectively stealing VAT refunds
              from KRA without any real underlying trade.
              The alert tells the analyst how many such connections exist and
              provides a button to filter the graph to CRITICAL-only so the
              suspicious cluster can be examined more closely. */}
          {criticalEdges.length > 0 && (
            <div className="rounded-xl border border-red-700/30 bg-red-950/20 p-4">
              <div className="flex items-start gap-2">
                <AlertTriangle className="h-4 w-4 text-red-400 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="text-xs font-medium text-red-300">Circular Flow Pattern Detected</p>
                  <p className="mt-1 text-2xs text-red-400/80">
                    {criticalEdges.length} CRITICAL–CRITICAL connection{criticalEdges.length!==1?'s':''} identified. These entities share multiple violation categories and may be involved in circular invoicing or VAT fraud schemes.
                  </p>
                  {/* Quick-filter button: shows only CRITICAL nodes so the analyst
                      can focus on the fraud cluster without distraction */}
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
