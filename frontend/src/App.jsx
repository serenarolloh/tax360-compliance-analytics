import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClientProvider }    from '@tanstack/react-query'
import { ReactQueryDevtools }     from '@tanstack/react-query-devtools'
import { AuthProvider }           from './lib/auth'
import { queryClient }            from './lib/api'
import { ProtectedRoute }         from './components/layout/ProtectedRoute'

import LoginPage     from './pages/LoginPage'
import DashboardPage from './pages/DashboardPage'
import {
  TaxpayersPage,
  RiskPage,
  CompliancePage,
  AnalyticsPage,
  ReportsPage,
  SettingsPage,
  NotFoundPage,
  UnauthorizedPage,
} from './pages/StubPages'

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            {/* Public */}
            <Route path="/login"        element={<LoginPage />} />
            <Route path="/unauthorized" element={<UnauthorizedPage />} />

            {/* Redirect root → dashboard */}
            <Route path="/" element={<Navigate to="/dashboard" replace />} />

            {/* Protected — all authenticated users */}
            <Route path="/dashboard" element={
              <ProtectedRoute><DashboardPage /></ProtectedRoute>
            } />
            <Route path="/taxpayers/*" element={
              <ProtectedRoute><TaxpayersPage /></ProtectedRoute>
            } />
            <Route path="/risk/*" element={
              <ProtectedRoute><RiskPage /></ProtectedRoute>
            } />
            <Route path="/compliance/*" element={
              <ProtectedRoute><CompliancePage /></ProtectedRoute>
            } />
            <Route path="/analytics" element={
              <ProtectedRoute><AnalyticsPage /></ProtectedRoute>
            } />
            <Route path="/reports" element={
              <ProtectedRoute><ReportsPage /></ProtectedRoute>
            } />

            {/* Admin only */}
            <Route path="/settings" element={
              <ProtectedRoute roles={['admin']}><SettingsPage /></ProtectedRoute>
            } />

            {/* 404 */}
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
      <ReactQueryDevtools initialIsOpen={false} />
    </QueryClientProvider>
  )
}