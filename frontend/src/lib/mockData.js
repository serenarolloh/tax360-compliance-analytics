import { subDays, format, subMonths } from 'date-fns'

// ── Helpers ───────────────────────────────────────────────────
const rand  = (min, max) => Math.random() * (max - min) + min
const randI = (min, max) => Math.floor(rand(min, max))
const pick  = (arr) => arr[randI(0, arr.length)]
const seeded = (seed) => {
  let s = seed
  return () => { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646 }
}

const KE_SECTORS    = ['Trade','Manufacturing','Logistics','Finance','Real Estate','Exports','Services','Agriculture','ICT','Construction','Energy','Tourism']
const KE_REGIONS    = ['Nairobi','Mombasa','Kisumu','Nakuru','Eldoret','Thika','Nyeri','Garissa','Machakos','Meru']
const COMPANY_WORDS = ['Holdings','Traders','Logistics','Ventures','Group','Exports','Industries','Solutions','Enterprises','Associates','Ltd','Corp']
const COMPANY_NAMES = [
  'Karani Holdings','Savanna Traders','Rift Logistics','Nairobi Brokers','Eastgate Ltd','Westlands Corp',
  'Mara Investments','Lamu Exports','Kisumu Ventures','Thika Mills','Garissa Goods','Eldoret Freight',
  'Nakuru Agri','Mombasa Traders','Nyeri Coffee','Machakos Build','Meru Agro','Kitale Farm',
  'Nanyuki Safari','Malindi Resorts','Kapiti Plains','Amboseli Tours','Turkana Energy','Isiolo Cattle',
  'Baringo Dairy','Embu Textile','Kakamega Mining','Kericho Tea','Bomet Harvest','Siaya Fish',
]

const RULE_CATALOG = [
  { id: 'R001', name: 'Late filing penalty',         category: 'Filing',     severity: 'high'     },
  { id: 'R002', name: 'VAT reconciliation mismatch', category: 'VAT',        severity: 'critical' },
  { id: 'R003', name: 'Income under-declaration',    category: 'Income Tax', severity: 'critical' },
  { id: 'R004', name: 'Withholding tax default',     category: 'WHT',        severity: 'high'     },
  { id: 'R005', name: 'Missing PAYE return',         category: 'PAYE',       severity: 'medium'   },
  { id: 'R006', name: 'Turnover threshold breach',   category: 'VAT',        severity: 'high'     },
  { id: 'R007', name: 'Residential status anomaly',  category: 'Residency',  severity: 'medium'   },
  { id: 'R008', name: 'Related-party transfer flag', category: 'Transfer Pricing', severity: 'high' },
  { id: 'R009', name: 'Capital gains omission',      category: 'CGT',        severity: 'medium'   },
  { id: 'R010', name: 'Customs duty shortfall',      category: 'Customs',    severity: 'low'      },
]

// ── Taxpayer list ─────────────────────────────────────────────
export const TAXPAYERS = Array.from({ length: 50 }, (_, i) => {
  const rng   = seeded(i * 137 + 42)
  const score = i < 12
    ? rand(0.5, 0.98) // top 12 are high risk
    : rng() * 0.55
  return {
    id:         `T-${String(10000 + i * 137).padStart(6, '0')}`,
    pin:        `P${String(1000000 + i * 9973).padStart(9, '0')}A`,
    name:       COMPANY_NAMES[i % COMPANY_NAMES.length] || `Company ${i + 1}`,
    sector:     KE_SECTORS[i % KE_SECTORS.length],
    region:     KE_REGIONS[i % KE_REGIONS.length],
    risk_score: Math.round(score * 100) / 100,
    violations: i < 5 ? randI(4, 8) : i < 15 ? randI(1, 4) : randI(0, 2),
    last_filed: format(subDays(new Date(), i * 12 + 3), 'dd MMM yyyy'),
    status:     i < 20 ? pick(['Active','Active','Active','Under Review']) : 'Active',
    tax_types:  ['VAT','PAYE', ...(rng() > 0.5 ? ['WHT'] : []), ...(rng() > 0.7 ? ['CGT'] : [])],
    turnover:   Math.round(rand(2, 800) * 1e6),
    employees:  randI(5, 500),
    registered: format(subDays(new Date(), randI(365 * 2, 365 * 15)), 'yyyy'),
  }
}).sort((a, b) => b.risk_score - a.risk_score)

// ── Score history for a single taxpayer ──────────────────────
export function mockScoreHistory(taxpayerId, months = 12) {
  const rng   = seeded(taxpayerId.charCodeAt(2) * 17)
  const base  = rng() * 0.4 + 0.4
  return Array.from({ length: months }, (_, i) => ({
    date:  format(subMonths(new Date(), months - 1 - i), 'MMM yy'),
    score: Math.min(1, Math.max(0.05, base + (rng() - 0.5) * 0.2 + i * 0.01)),
  }))
}

// ── Compliance results for a taxpayer ────────────────────────
export function mockComplianceResults(taxpayerId) {
  const rng    = seeded(taxpayerId.charCodeAt(2) * 31)
  const count  = Math.floor(rng() * 6) + 1
  return RULE_CATALOG.slice(0, count).map(rule => ({
    ...rule,
    taxpayer_id: taxpayerId,
    triggered:   true,
    score_impact: parseFloat((rng() * 0.25).toFixed(3)),
    period:      format(subMonths(new Date(), Math.floor(rng() * 8) + 1), 'MMM yyyy'),
    amount_ksh:  rng() > 0.5 ? Math.round(rng() * 4_000_000) : null,
    notes:       rng() > 0.7 ? 'Referred to audit desk' : null,
  }))
}

// ── Filing history for a taxpayer ────────────────────────────
export function mockFilingHistory(taxpayerId) {
  const rng = seeded(taxpayerId.charCodeAt(3) * 23)
  return Array.from({ length: 12 }, (_, i) => {
    const due = subMonths(new Date(), i + 1)
    const filed = rng() > 0.2
    const late  = filed && rng() > 0.65
    return {
      period:    format(due, 'MMM yyyy'),
      type:      pick(['VAT', 'PAYE', 'Income Tax', 'WHT']),
      due_date:  format(due, 'dd MMM yyyy'),
      filed:     filed,
      late:      late,
      amount_ksh: filed ? Math.round(rng() * 2_000_000) : null,
      status:    filed ? (late ? 'Late' : 'On time') : 'Missing',
    }
  })
}

// ── Anomaly flags ─────────────────────────────────────────────
export const ANOMALY_FLAGS = TAXPAYERS.slice(0, 18).map((t, i) => {
  const rng = seeded(i * 53)
  return {
    id:             `AF-${String(2025001 + i).padStart(8, '0')}`,
    taxpayer_id:    t.id,
    taxpayer_name:  t.name,
    sector:         t.sector,
    anomaly_score:  parseFloat((0.6 + rng() * 0.39).toFixed(3)),
    features:       [
      { name: 'vat_ratio',     value: parseFloat((rng() * 3).toFixed(2)),    contribution: parseFloat((rng() * 0.3).toFixed(3)) },
      { name: 'filing_gap',    value: parseFloat((rng() * 180).toFixed(0)),  contribution: parseFloat((rng() * 0.25).toFixed(3)) },
      { name: 'income_delta',  value: parseFloat(((rng() - 0.3) * 100).toFixed(1)), contribution: parseFloat((rng() * 0.2).toFixed(3)) },
      { name: 'sector_z_score',value: parseFloat((rng() * 4).toFixed(2)),    contribution: parseFloat((rng() * 0.15).toFixed(3)) },
    ],
    flagged_date:   format(subDays(new Date(), i * 3), 'dd MMM yyyy'),
    status:         pick(['New', 'New', 'Under Review', 'Escalated', 'Closed']),
    assigned_to:    rng() > 0.5 ? pick(['A. Mwangi','J. Kariuki','F. Omondi','N. Wanjiku']) : null,
  }
})

// ── Risk distribution summary ─────────────────────────────────
export const RISK_DISTRIBUTION = (() => {
  const counts = { critical: 0, high: 0, medium: 0, low: 0, none: 0 }
  TAXPAYERS.forEach(t => {
    const s = t.risk_score
    if (s >= 0.8) counts.critical++
    else if (s >= 0.6) counts.high++
    else if (s >= 0.4) counts.medium++
    else if (s >= 0.2) counts.low++
    else counts.none++
  })
  return { counts, total: TAXPAYERS.length }
})()

// ── Compliance catalog stats ──────────────────────────────────
export const COMPLIANCE_CATALOG = RULE_CATALOG.map((rule, i) => ({
  ...rule,
  triggered_count: [187, 143, 98, 76, 62, 54, 41, 38, 29, 17][i],
  avg_impact:       parseFloat((0.05 + Math.random() * 0.2).toFixed(3)),
  last_triggered:   format(subDays(new Date(), i * 4 + 1), 'dd MMM yyyy'),
}))
