import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { taxpayersApi, riskApi, complianceApi, analyticsApi, adminApi, auditApi, featuresApi, apiClient } from '../lib/api'

// ── Query keys ────────────────────────────────────────────────
export const QK = {
  taxpayers:          (params)   => ['taxpayers', params],
  taxpayer:           (id)       => ['taxpayer', id],
  riskScore:          (id)       => ['risk-score', id],
  riskHistory:        (id)       => ['risk-history', id],
  riskDistrib:        ()         => ['risk-distribution'],
  topRisk:            (limit)    => ['top-risk', limit],
  compliance:         (params)   => ['compliance', params],
  compCatalog:        ()         => ['compliance-catalog'],
  anomalies:          (params)   => ['anomalies', params],
  analyticsSummary:   ()         => ['analytics-summary'],
  analyticsTrends:    (p)        => ['analytics-trends', p],
  sectorBreakdown:    ()         => ['sector-breakdown'],
  turnoverBreakdown:  ()         => ['turnover-breakdown'],
  bandTrends:         (n)        => ['band-trends', n],
  complianceSummary:  ()         => ['compliance-summary'],
  riskMap:            ()         => ['risk-map'],
  networkCentrality:  ()         => ['network-centrality'],
  auditTrail:         (params)   => ['audit-trail', params],
  features:           (id)       => ['features', id],
  systemHealth:       ()         => ['system-health'],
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
    queryFn:  () => riskApi.latestScore(taxpayerId),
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

export function useRiskHistory(taxpayerId) {
  return useQuery({
    queryKey: QK.riskHistory(taxpayerId),
    queryFn:  () => riskApi.history(taxpayerId),
    enabled:  Boolean(taxpayerId),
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
    staleTime: Infinity,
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
    staleTime: 1000 * 60 * 10,
  })
}

export function useAnalyticsTrends(period = '30d') {
  return useQuery({
    queryKey: QK.analyticsTrends(period),
    queryFn:  () => analyticsApi.trends(period),
  })
}

export function useSectorBreakdown() {
  return useQuery({
    queryKey: QK.sectorBreakdown(),
    queryFn:  analyticsApi.sectorBreak,
    staleTime: 1000 * 60 * 10,
  })
}

export function useTurnoverBreakdown() {
  return useQuery({
    queryKey: QK.turnoverBreakdown(),
    queryFn:  analyticsApi.turnoverBreak,
    staleTime: 1000 * 60 * 10,
  })
}

export function useBandTrends(nMonths = 12) {
  return useQuery({
    queryKey: QK.bandTrends(nMonths),
    queryFn:  () => analyticsApi.bandTrends(nMonths),
    staleTime: 1000 * 60 * 10,
  })
}

export function useComplianceSummary() {
  return useQuery({
    queryKey: QK.complianceSummary(),
    queryFn:  analyticsApi.complianceSummary,
    staleTime: 1000 * 60 * 5,
  })
}

export function useRiskMap() {
  return useQuery({
    queryKey: QK.riskMap(),
    queryFn:  analyticsApi.riskMap,
    staleTime: 1000 * 60 * 10,
  })
}

export function useNetworkCentrality() {
  return useQuery({
    queryKey: QK.networkCentrality(),
    queryFn:  analyticsApi.networkCentrality,
    staleTime: 1000 * 60 * 5,
  })
}

// ── Audit trail ───────────────────────────────────────────────
export function useAuditTrail(params = {}) {
  return useQuery({
    queryKey: QK.auditTrail(params),
    queryFn:  () => auditApi.trail(params),
    staleTime: 1000 * 30,
  })
}

// ── Features (for SHAP explainability) ───────────────────────
export function useFeatures(taxpayerId) {
  return useQuery({
    queryKey: QK.features(taxpayerId),
    queryFn:  () => featuresApi.get(taxpayerId),
    enabled:  Boolean(taxpayerId),
  })
}

export function useShapContributions(taxpayerId, topK = 8) {
  return useQuery({
    queryKey: ['shap', taxpayerId, topK],
    queryFn:  () => featuresApi.shap(taxpayerId, topK),
    enabled:  Boolean(taxpayerId),
    staleTime: 1000 * 60 * 10,
  })
}

// ── System ────────────────────────────────────────────────────
export function useSystemHealth() {
  return useQuery({
    queryKey: QK.systemHealth(),
    queryFn:  () => apiClient.get('/health').then(r => r.data),
    staleTime: 1000 * 30,
    retry:    false,
  })
}

// ── Admin mutations ───────────────────────────────────────────
export function useAdminRescore(token) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => adminApi.rescore(token),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: QK.riskDistrib() })
      qc.invalidateQueries({ queryKey: QK.analyticsSummary() })
      qc.invalidateQueries({ queryKey: QK.systemHealth() })
    },
  })
}

export function useAdminBackfill(token) {
  return useMutation({
    mutationFn: () => adminApi.backfillHistory(token),
  })
}

export function useAdminSeed(token) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (opts) => adminApi.seed(token, opts),
    onSuccess: () => {
      qc.invalidateQueries()
    },
  })
}
