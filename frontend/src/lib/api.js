import axios from 'axios'
import { QueryClient } from '@tanstack/react-query'

// ── Axios instance ────────────────────────────────────────────
export const apiClient = axios.create({
  baseURL: '/api',
  timeout: 15_000,
  headers: { 'Content-Type': 'application/json' },
})

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('tax360_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

apiClient.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('tax360_token')
      localStorage.removeItem('tax360_user')
      window.location.href = '/login'
    }
    return Promise.reject(error)
  }
)

// ── React Query client ────────────────────────────────────────
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime:            1000 * 60 * 5,
      gcTime:               1000 * 60 * 30,
      retry:                2,
      refetchOnWindowFocus: false,
    },
  },
})

// ── API helpers ───────────────────────────────────────────────

export const authApi = {
  login:   (credentials) => apiClient.post('/auth/login', credentials).then(r => r.data),
  logout:  ()            => apiClient.post('/auth/logout').then(r => r.data),
  me:      ()            => apiClient.get('/auth/me').then(r => r.data),
  refresh: ()            => apiClient.post('/auth/refresh').then(r => r.data),
}

export const taxpayersApi = {
  list:   (params) => apiClient.get('/taxpayers', { params }).then(r => r.data),
  get:    (id)     => apiClient.get(`/taxpayers/${id}`).then(r => r.data),
  search: (q)      => apiClient.get('/taxpayers/search', { params: { q } }).then(r => r.data),
}

export const riskApi = {
  score:        (taxpayerId)        => apiClient.post('/score', { taxpayer_id: taxpayerId }).then(r => r.data),
  batchScore:   (ids)               => apiClient.post('/score/batch', { taxpayer_ids: ids }).then(r => r.data),
  latestScore:  (taxpayerId)        => apiClient.get(`/score/${taxpayerId}`).then(r => r.data),
  history:      (taxpayerId)        => apiClient.get(`/score/history/${taxpayerId}`).then(r => r.data),
  distribution: ()                  => apiClient.get('/score/distribution').then(r => r.data),
  topRisk:      (limit = 20, band)  => apiClient.get('/score/top-risk', { params: { limit, risk_band: band } }).then(r => r.data),
}

export const complianceApi = {
  evaluate:   (taxpayerId) => apiClient.post('/compliance/evaluate', { taxpayer_id: taxpayerId }).then(r => r.data),
  catalog:    ()           => apiClient.get('/compliance/catalog').then(r => r.data),
  results:    (params)     => apiClient.get('/compliance/results', { params }).then(r => r.data),
  anomalies:  (params)     => apiClient.get('/compliance/anomalies', { params }).then(r => r.data),
  updateFlag: (id, data)   => apiClient.patch(`/compliance/flags/${id}`, null, { params: data }).then(r => r.data),
}

export const analyticsApi = {
  summary:          ()         => apiClient.get('/analytics/summary').then(r => r.data),
  trends:           (period)   => apiClient.get('/analytics/trends', { params: { period } }).then(r => r.data),
  sectorBreak:      ()         => apiClient.get('/analytics/sector-breakdown').then(r => r.data),
  turnoverBreak:    ()         => apiClient.get('/analytics/turnover-breakdown').then(r => r.data),
  bandTrends:       (nMonths)  => apiClient.get('/analytics/band-trends', { params: { n_months: nMonths } }).then(r => r.data),
  complianceSummary:()         => apiClient.get('/analytics/compliance-summary').then(r => r.data),
  riskMap:          ()         => apiClient.get('/analytics/risk-map').then(r => r.data),
  networkCentrality:()         => apiClient.get('/analytics/network-centrality').then(r => r.data),
}

export const auditApi = {
  trail: (params) => apiClient.get('/audit-trail', { params }).then(r => r.data),
}

export const featuresApi = {
  get:  (taxpayerId)          => apiClient.get(`/features/${taxpayerId}`).then(r => r.data),
  shap: (taxpayerId, topK=8) => apiClient.get(`/features/${taxpayerId}/shap`, { params: { top_k: topK } }).then(r => r.data),
}

export const adminApi = {
  reload:          (token) => apiClient.post('/admin/reload',          { token }).then(r => r.data),
  rescore:         (token) => apiClient.post('/admin/rescore',         { token }).then(r => r.data),
  backfillHistory: (token) => apiClient.post('/admin/backfill-history', { token, clear_existing: true }).then(r => r.data),
  seed:            (token, opts = {}) => apiClient.post('/admin/seed', { token, from_csv: true, ...opts }).then(r => r.data),
}
