import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../lib/auth'
import { Spinner } from '../ui/primitives'

/**
 * ProtectedRoute — wraps routes that require authentication.
 * Redirects to /login with the current path saved in state
 * so the user is returned here after signing in.
 */
export function ProtectedRoute({ children, roles }) {
  const { isAuthenticated, user } = useAuth()
  const location = useLocation()

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  // Optional role gating
  if (roles && user?.role && !roles.includes(user.role)) {
    return <Navigate to="/unauthorized" replace />
  }

  return children
}
