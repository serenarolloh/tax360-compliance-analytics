import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClientProvider }    from '@tanstack/react-query'
import { ReactQueryDevtools }     from '@tanstack/react-query-devtools'
import { AuthProvider }           from './lib/auth'
import { queryClient }            from './lib/api'
import { ProtectedRoute }         from './components/layout/ProtectedRoute'

import LoginPage              from './pages/LoginPage'
import DashboardPage          from './pages/DashboardPage'
import TaxpayersPage          from './pages/TaxpayersPage'
import TaxpayerProfilePage    from './pages/TaxpayerProfilePage'
import RiskScoreDashboard     from './pages/RiskScoreDashboard'
import CompliancePage         from './pages/CompliancePage'
import AnomalyFlagsPage       from './pages/AnomalyFlagsPage'
import AnalyticsPage          from './pages/AnalyticsPage'
import ReportsPage            from './pages/ReportsPage'
import SettingsPage           from './pages/SettingsPage'
import NetworkPage            from './pages/NetworkPage'
import AuditTrailPage         from './pages/AuditTrailPage'
import { NotFoundPage, UnauthorizedPage } from './pages/StubPages'

const Guard = ({ children, roles }) => (
  <ProtectedRoute roles={roles}>{children}</ProtectedRoute>
)

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login"        element={<LoginPage />} />
            <Route path="/unauthorized" element={<UnauthorizedPage />} />
            <Route path="/"             element={<Navigate to="/dashboard" replace />} />

            <Route path="/dashboard"            element={<Guard><DashboardPage /></Guard>} />
            <Route path="/taxpayers"            element={<Guard><TaxpayersPage /></Guard>} />
            <Route path="/taxpayers/:id"        element={<Guard><TaxpayerProfilePage /></Guard>} />
            <Route path="/risk"                 element={<Guard><RiskScoreDashboard /></Guard>} />
            <Route path="/compliance"           element={<Guard><CompliancePage /></Guard>} />
            <Route path="/compliance/anomalies" element={<Guard><AnomalyFlagsPage /></Guard>} />

            <Route path="/analytics"   element={<Guard><AnalyticsPage /></Guard>} />
            <Route path="/reports"     element={<Guard><ReportsPage /></Guard>} />
            <Route path="/network"     element={<Guard><NetworkPage /></Guard>} />
            <Route path="/audit-trail" element={<Guard><AuditTrailPage /></Guard>} />
            <Route path="/settings"    element={<Guard roles={['admin']}><SettingsPage /></Guard>} />
            <Route path="*"            element={<NotFoundPage />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
      <ReactQueryDevtools initialIsOpen={false} />
    </QueryClientProvider>
  )
}
