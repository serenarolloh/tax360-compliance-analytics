// ─────────────────────────────────────────────────────────────────────────────
// RiskDashboard.jsx  —  Screen 1: Risk Score Dashboard
// Endpoints: GET /risks   GET /score/policy
// ─────────────────────────────────────────────────────────────────────────────
import { useState, useMemo } from 'react';
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend, AreaChart, Area, CartesianGrid,
} from 'recharts';
import {
  COLORS, RiskPill, StatCard, Spinner, EmptyState,
  SectionHeader, PageShell, Btn, Select, Input,
} from './ui.jsx';
import { useRisks, useScorePolicy } from '../api/hooks.js';

// ── helpers ───────────────────────────────────────────────────────────────────
function bucketScores(rows) {
  const buckets = Array.from({ length: 10 }, (_, i) => ({
    label: `${i * 10}–${i * 10 + 10}`,
    count: 0,
    start: i * 10,
  }));
  rows.forEach(r => {
    const idx = Math.min(Math.floor((r.final_score ?? 0) * 10), 9);
    buckets[idx].count++;
  });
  return buckets;
}

function bandCounts(rows) {
  const acc = { HIGH: 0, MEDIUM: 0, LOW: 0 };
  rows.forEach(r => {
    const b = (r.risk_band ?? '').toUpperCase();
    if (b in acc) acc[b]++;
  });
  return [
    { name: 'High',   value: acc.HIGH,   color: COLORS.red   },
    { name: 'Medium', value: acc.MEDIUM, color: COLORS.amber  },
    { name: 'Low',    value: acc.LOW,    color: COLORS.green  },
  ];
}

// ── Custom tooltip ────────────────────────────────────────────────────────────
function ChartTip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div style={{
      background: COLORS.navy, color: '#fff', padding: '8px 14px',
      borderRadius: 8, fontSize: 12, boxShadow: '0 4px 16px rgba(0,0,0,0.2)',
    }}>
      <div style={{ fontWeight: 700, marginBottom: 4 }}>{label}</div>
      {payload.map(p => (
        <div key={p.name} style={{ color: p.color ?? '#fff' }}>
          {p.name}: <strong>{p.value}</strong>
        </div>
      ))}
    </div>
  );
}

// ── Top-risk table ────────────────────────────────────────────────────────────
function TopRiskTable({ rows, onSelect }) {
  const [sort, setSort]   = useState({ col: 'final_score', dir: 'desc' });
  const [search, setSearch] = useState('');
  const [page, setPage]   = useState(0);
  const PAGE = 10;

  const filtered = useMemo(() => {
    let r = [...rows];
    if (search) r = r.filter(x => x.taxpayer_id.toLowerCase().includes(search.toLowerCase()));
    r.sort((a, b) => {
      const av = a[sort.col] ?? 0, bv = b[sort.col] ?? 0;
      return sort.dir === 'asc' ? (av > bv ? 1 : -1) : (av < bv ? 1 : -1);
    });
    return r;
  }, [rows, sort, search]);

  const pages   = Math.ceil(filtered.length / PAGE);
  const visible = filtered.slice(page * PAGE, page * PAGE + PAGE);

  const Col = ({ col, label }) => (
    <th
      onClick={() => setSort(s => ({ col, dir: s.col === col && s.dir === 'desc' ? 'asc' : 'desc' }))}
      style={{
        padding: '12px 16px', textAlign: 'left', fontSize: 11,
        fontWeight: 700, color: COLORS.muted, textTransform: 'uppercase',
        letterSpacing: '0.07em', cursor: 'pointer', whiteSpace: 'nowrap',
        borderBottom: `2px solid ${COLORS.border}`,
        background: sort.col === col ? COLORS.greenPale : 'transparent',
      }}
    >
      {label} {sort.col === col ? (sort.dir === 'asc' ? '↑' : '↓') : ''}
    </th>
  );

  return (
    <div style={{ background: COLORS.white, borderRadius: 12, border: `1px solid ${COLORS.border}`, overflow: 'hidden', boxShadow: '0 2px 8px rgba(43,52,71,0.06)' }}>
      {/* table toolbar */}
      <div style={{ padding: '16px 20px', borderBottom: `1px solid ${COLORS.border}`, display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
        <Input value={search} onChange={v => { setSearch(v); setPage(0); }} placeholder="Search taxpayer ID…" icon="🔍" />
        <span style={{ fontSize: 12, color: COLORS.muted, marginLeft: 'auto' }}>
          {filtered.length} taxpayer{filtered.length !== 1 ? 's' : ''}
        </span>
      </div>

      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>
              <Col col="rank"        label="Rank" />
              <Col col="taxpayer_id" label="Taxpayer ID" />
              <Col col="final_score" label="Final Score" />
              <Col col="ml_score"    label="ML Score" />
              <Col col="rule_score"  label="Rule Score" />
              <th style={{ padding: '12px 16px', fontSize: 11, fontWeight: 700, color: COLORS.muted, textTransform: 'uppercase', letterSpacing: '0.07em', borderBottom: `2px solid ${COLORS.border}` }}>Band</th>
              <th style={{ padding: '12px 16px', fontSize: 11, fontWeight: 700, color: COLORS.muted, textTransform: 'uppercase', letterSpacing: '0.07em', borderBottom: `2px solid ${COLORS.border}` }}>Top Driver</th>
              <th style={{ padding: '12px 16px', borderBottom: `2px solid ${COLORS.border}` }}></th>
            </tr>
          </thead>
          <tbody>
            {visible.map((row, i) => {
              const topFeat = row.top_features?.[0];
              return (
                <tr
                  key={row.taxpayer_id}
                  style={{ background: i % 2 === 0 ? COLORS.white : COLORS.bone, transition: 'background 0.12s' }}
                  onMouseEnter={e => e.currentTarget.style.background = COLORS.greenPale}
                  onMouseLeave={e => e.currentTarget.style.background = i % 2 === 0 ? COLORS.white : COLORS.bone}
                >
                  <td style={{ padding: '12px 16px', fontSize: 13, color: COLORS.muted, fontFamily: "'DM Mono', monospace" }}>
                    {row.rank ?? page * PAGE + i + 1}
                  </td>
                  <td style={{ padding: '12px 16px', fontSize: 13, fontWeight: 700, color: COLORS.navy, fontFamily: "'DM Mono', monospace" }}>
                    {row.taxpayer_id}
                  </td>
                  <td style={{ padding: '12px 16px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <div style={{
                        width: 60, height: 6, borderRadius: 3,
                        background: COLORS.boneDeep, overflow: 'hidden',
                      }}>
                        <div style={{
                          width: `${(row.final_score ?? 0) * 100}%`, height: '100%',
                          background: row.final_score > 0.7 ? COLORS.red : row.final_score > 0.4 ? COLORS.amber : COLORS.green,
                          borderRadius: 3,
                        }} />
                      </div>
                      <span style={{ fontSize: 13, fontWeight: 700, fontFamily: "'DM Mono', monospace", color: COLORS.ink }}>
                        {(row.final_score ?? 0).toFixed(3)}
                      </span>
                    </div>
                  </td>
                  <td style={{ padding: '12px 16px', fontSize: 12, color: COLORS.muted, fontFamily: "'DM Mono', monospace" }}>
                    {row.ml_score != null ? row.ml_score.toFixed(3) : '—'}
                  </td>
                  <td style={{ padding: '12px 16px', fontSize: 12, color: COLORS.muted, fontFamily: "'DM Mono', monospace" }}>
                    {row.rule_score != null ? row.rule_score.toFixed(3) : '—'}
                  </td>
                  <td style={{ padding: '12px 16px' }}>
                    <RiskPill band={row.risk_band} />
                  </td>
                  <td style={{ padding: '12px 16px', fontSize: 12, color: COLORS.muted, maxWidth: 180 }}>
                    {topFeat ? (
                      <span style={{ fontFamily: "'DM Mono', monospace", fontSize: 11 }}>
                        {topFeat.feature ?? topFeat.name ?? JSON.stringify(topFeat).slice(0, 40)}
                      </span>
                    ) : '—'}
                  </td>
                  <td style={{ padding: '12px 16px' }}>
                    <Btn small variant="ghost" onClick={() => onSelect?.(row.taxpayer_id)}>
                      View →
                    </Btn>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* pagination */}
      {pages > 1 && (
        <div style={{ padding: '12px 20px', borderTop: `1px solid ${COLORS.border}`, display: 'flex', gap: 8, justifyContent: 'flex-end', alignItems: 'center' }}>
          <span style={{ fontSize: 12, color: COLORS.muted }}>Page {page + 1} of {pages}</span>
          <Btn small variant="ghost" disabled={page === 0} onClick={() => setPage(p => p - 1)}>← Prev</Btn>
          <Btn small variant="ghost" disabled={page >= pages - 1} onClick={() => setPage(p => p + 1)}>Next →</Btn>
        </div>
      )}
    </div>
  );
}

// ── Main component ────────────────────────────────────────────────────────────
export default function RiskDashboard({ onSelectTaxpayer }) {
  const [bandFilter, setBandFilter] = useState('');
  const [limit, setLimit]           = useState(100);

  const { data: rows = [], isLoading, error, refetch } = useRisks({ limit, risk_band: bandFilter || undefined });
  const { data: policy } = useScorePolicy();

  const distribution  = useMemo(() => bucketScores(rows), [rows]);
  const bands         = useMemo(() => bandCounts(rows), [rows]);
  const avgScore      = rows.length ? (rows.reduce((s, r) => s + (r.final_score ?? 0), 0) / rows.length).toFixed(3) : '—';
  const highRiskCount = rows.filter(r => r.risk_band?.toUpperCase() === 'HIGH').length;

  if (error) return (
    <PageShell>
      <EmptyState icon="⚠️" title="Failed to load risk data" sub={error.message} />
    </PageShell>
  );

  return (
    <PageShell>
      {/* ── Fonts ── */}
      <link href="https://fonts.googleapis.com/css2?family=Playfair+Display:wght@700;800&family=DM+Sans:wght@400;500;600;700&family=DM+Mono:wght@400;500;700&display=swap" rel="stylesheet" />

      {/* ── Page header ── */}
      <div style={{ marginBottom: 32 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 4 }}>
          <div style={{
            width: 36, height: 36, borderRadius: 10,
            background: COLORS.navy, display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: 18,
          }}>🎯</div>
          <h1 style={{
            margin: 0, fontSize: 28, fontWeight: 800, color: COLORS.ink,
            fontFamily: "'Playfair Display', serif",
          }}>Risk Score Dashboard</h1>
        </div>
        <p style={{ margin: '4px 0 0 48px', fontSize: 14, color: COLORS.muted }}>
          Real-time compliance risk ranking across all registered taxpayers
        </p>
      </div>

      {/* ── Filters bar ── */}
      <div style={{ display: 'flex', gap: 12, marginBottom: 28, flexWrap: 'wrap', alignItems: 'center' }}>
        <Select
          value={bandFilter}
          onChange={v => setBandFilter(v)}
          placeholder="All Risk Bands"
          options={[
            { value: 'HIGH',   label: '🔴 High Risk' },
            { value: 'MEDIUM', label: '🟡 Medium Risk' },
            { value: 'LOW',    label: '🟢 Low Risk' },
          ]}
        />
        <Select
          value={limit}
          onChange={v => setLimit(Number(v))}
          options={[
            { value: 50,  label: 'Top 50' },
            { value: 100, label: 'Top 100' },
            { value: 250, label: 'Top 250' },
            { value: 500, label: 'Top 500' },
          ]}
        />
        <Btn variant="secondary" small onClick={() => refetch()}>⟳ Refresh</Btn>
        {policy && (
          <span style={{ fontSize: 12, color: COLORS.muted, marginLeft: 'auto' }}>
            Policy: <strong style={{ color: COLORS.ink }}>{JSON.stringify(policy).slice(0, 60)}…</strong>
          </span>
        )}
      </div>

      {isLoading ? <Spinner /> : (
        <>
          {/* ── Stat cards ── */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 16, marginBottom: 32 }}>
            <StatCard label="Total Loaded"   value={rows.length}    icon="📋" accent={COLORS.navy}  sub={`limit: ${limit}`} />
            <StatCard label="High Risk"       value={highRiskCount}  icon="🚨" accent={COLORS.red}   sub={`${rows.length ? ((highRiskCount / rows.length) * 100).toFixed(1) : 0}% of total`} />
            <StatCard label="Medium Risk"     value={bands[1]?.value ?? 0} icon="⚠️" accent={COLORS.amber} />
            <StatCard label="Low Risk"        value={bands[2]?.value ?? 0} icon="✅" accent={COLORS.green} />
            <StatCard label="Avg Final Score" value={avgScore}       icon="📊" accent={COLORS.sky} />
          </div>

          {/* ── Charts row ── */}
          <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: 20, marginBottom: 32 }}>
            {/* Score distribution */}
            <div style={{ background: COLORS.white, borderRadius: 12, border: `1px solid ${COLORS.border}`, padding: '24px', boxShadow: '0 2px 8px rgba(43,52,71,0.06)' }}>
              <SectionHeader title="Score Distribution" sub="Count of taxpayers by final risk score bucket" />
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={distribution} barSize={24}>
                  <CartesianGrid strokeDasharray="3 3" stroke={COLORS.boneDeep} />
                  <XAxis dataKey="label" tick={{ fontSize: 10, fill: COLORS.muted }} />
                  <YAxis tick={{ fontSize: 10, fill: COLORS.muted }} />
                  <Tooltip content={<ChartTip />} />
                  <Bar dataKey="count" name="Taxpayers" radius={[4, 4, 0, 0]}>
                    {distribution.map((entry, i) => (
                      <Cell key={i} fill={
                        entry.start >= 7 ? COLORS.red :
                        entry.start >= 4 ? COLORS.amber :
                        COLORS.green
                      } />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            {/* Band breakdown donut */}
            <div style={{ background: COLORS.white, borderRadius: 12, border: `1px solid ${COLORS.border}`, padding: '24px', boxShadow: '0 2px 8px rgba(43,52,71,0.06)' }}>
              <SectionHeader title="Risk Bands" sub="Portfolio composition" />
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie data={bands} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={60} outerRadius={90} paddingAngle={3}>
                    {bands.map((b, i) => <Cell key={i} fill={b.color} />)}
                  </Pie>
                  <Tooltip formatter={(v, n) => [`${v} taxpayers`, n]} />
                  <Legend iconType="circle" iconSize={10} wrapperStyle={{ fontSize: 12 }} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* ── Top-risk table ── */}
          <SectionHeader
            title="Top-Risk Taxpayers"
            sub="Sorted by final composite score (ML + rule-based)"
            right={
              <Btn variant="secondary" small onClick={() => {
                const csv = [
                  ['rank','taxpayer_id','final_score','risk_band'].join(','),
                  ...rows.map(r => [r.rank,r.taxpayer_id,r.final_score,r.risk_band].join(','))
                ].join('\n');
                const a = document.createElement('a');
                a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
                a.download = 'tax360_risks.csv';
                a.click();
              }}>⬇ Export CSV</Btn>
            }
          />
          <TopRiskTable rows={rows} onSelect={onSelectTaxpayer} />
        </>
      )}
    </PageShell>
  );
}