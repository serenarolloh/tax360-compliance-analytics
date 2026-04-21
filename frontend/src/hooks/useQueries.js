import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { taxpayersApi, riskApi, complianceApi, analyticsApi } from '../lib/api'

// ── Query keys ────────────────────────────────────────────────
export const QK = {
  taxpayers:      (params)  => ['taxpayers', params],
  taxpayer:       (id)      => ['taxpayer', id],
  riskScore:      (id)      => ['risk-score', id],
  riskHistory:    (id)      => ['risk-history', id],
  riskDistrib:    ()        => ['risk-distribution'],
  topRisk:        (limit)   => ['top-risk', limit],
  compliance:     (params)  => ['compliance', params],
  compCatalog:    ()        => ['compliance-catalog'],
  anomalies:      (params)  => ['anomalies', params],
  analyticsSummary: ()      => ['analytics-summary'],
  analyticsTrends:  (p)     => ['analytics-trends', p],
}

// ── Taxpayers ─────────────────────────────────────────────────
export function useTaxpayers(params = {}) {
  return useQuery({
    queryKey: QK.taxpayers(params),
    queryFn:  () => taxpayersApi.list(params),
  })
}

export function useTaxpayer(id) {
  return useQuery({
    queryKey: QK.taxpayer(id),
    queryFn:  () => taxpayersApi.get(id),
    enabled:  Boolean(id),
  })
}

// ── Risk ──────────────────────────────────────────────────────
export function useRiskScore(taxpayerId) {
  return useQuery({
    queryKey: QK.riskScore(taxpayerId),
    queryFn:  () => riskApi.score(taxpayerId),
    enabled:  Boolean(taxpayerId),
  })
}

export function useRiskDistribution() {
  return useQuery({
    queryKey: QK.riskDistrib(),
    queryFn:  riskApi.distribution,
  })
}

export function useTopRisk(limit = 20) {
  return useQuery({
    queryKey: QK.topRisk(limit),
    queryFn:  () => riskApi.topRisk(limit),
  })
}

export function useScoreMutation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (taxpayerId) => riskApi.score(taxpayerId),
    onSuccess: (data, taxpayerId) => {
      qc.setQueryData(QK.riskScore(taxpayerId), data)
      qc.invalidateQueries({ queryKey: QK.topRisk() })
    },
  })
}

// ── Compliance ────────────────────────────────────────────────
export function useComplianceResults(params = {}) {
  return useQuery({
    queryKey: QK.compliance(params),
    queryFn:  () => complianceApi.results(params),
  })
}

export function useComplianceCatalog() {
  return useQuery({
    queryKey: QK.compCatalog(),
    queryFn:  complianceApi.catalog,
    staleTime: Infinity, // catalog rarely changes
  })
}

export function useAnomalies(params = {}) {
  return useQuery({
    queryKey: QK.anomalies(params),
    queryFn:  () => complianceApi.anomalies(params),
  })
}

export function useEvaluateMutation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (taxpayerId) => complianceApi.evaluate(taxpayerId),
    onSuccess: (_, taxpayerId) => {
      qc.invalidateQueries({ queryKey: QK.compliance({ taxpayer_id: taxpayerId }) })
    },
  })
}

// ── Analytics ─────────────────────────────────────────────────
export function useAnalyticsSummary() {
  return useQuery({
    queryKey: QK.analyticsSummary(),
    queryFn:  analyticsApi.summary,
    staleTime: 1000 * 60 * 10, // 10 min
  })
}

export function useAnalyticsTrends(period = '30d') {
  return useQuery({
    queryKey: QK.analyticsTrends(period),
    queryFn:  () => analyticsApi.trends(period),
  })
}