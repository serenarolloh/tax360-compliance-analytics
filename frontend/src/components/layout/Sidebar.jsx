import { NavLink, useLocation } from 'react-router-dom'
import clsx from 'clsx'
import {
  LayoutDashboard,
  Users,
  AlertTriangle,
  ShieldCheck,
  BarChart3,
  FileText,
  Settings,
  LogOut,
  ChevronRight,
  Network,
  ClipboardList,
} from 'lucide-react'
import { useAuth } from '../../lib/auth'

const NAV = [
  {
    group: 'Analytics',
    items: [
      { to: '/dashboard',   label: 'Dashboard',    icon: LayoutDashboard },
      { to: '/taxpayers',   label: 'Taxpayers',    icon: Users           },
      { to: '/risk',        label: 'Risk Scores',  icon: AlertTriangle   },
      { to: '/compliance',  label: 'Compliance',   icon: ShieldCheck     },
    ],
  },
  {
    group: 'Insights',
    items: [
      { to: '/analytics',   label: 'Analytics',    icon: BarChart3       },
      { to: '/reports',     label: 'Reports',      icon: FileText        },
      { to: '/network',     label: 'Network',      icon: Network         },
    ],
  },
  {
    group: 'System',
    items: [
      { to: '/audit-trail', label: 'Audit Trail',  icon: ClipboardList   },
      { to: '/settings',    label: 'Settings',     icon: Settings        },
    ],
  },
]

const ROLE_BADGE = {
  admin:               { label: 'Admin',               cls: 'bg-moss-900/60 text-moss-300 border-moss-700/40' },
  compliance_officer:  { label: 'Compliance Officer',  cls: 'bg-blue-950/50 text-blue-300 border-blue-700/40' },
  analyst:             { label: 'Compliance Officer',  cls: 'bg-blue-950/50 text-blue-300 border-blue-700/40' },
  auditor:             { label: 'Auditor',             cls: 'bg-yellow-950/40 text-yellow-300 border-yellow-700/30' },
  readonly:            { label: 'Read-only',           cls: 'bg-navy-700/50 text-slate-400 border-white/10' },
}

export function Sidebar({ collapsed = false }) {
  const { user, logout } = useAuth()
  const location = useLocation()
  const role = user?.role || 'readonly'
  const rb = ROLE_BADGE[role] || ROLE_BADGE.readonly

  return (
    <aside
      className={clsx(
        'flex h-screen flex-col border-r border-white/5 bg-navy-900',
        'transition-all duration-300',
        collapsed ? 'w-14' : 'w-[240px]'
      )}
    >
      {/* Logo / wordmark */}
      <div className="flex h-14 items-center gap-2.5 border-b border-white/5 px-4">
        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded bg-moss-600/20 border border-moss-600/40">
          <span className="font-display text-xs font-normal text-moss-400">T</span>
        </div>
        {!collapsed && (
          <div className="min-w-0">
            <span className="font-display text-sm text-slate-100 leading-none">Tax</span>
            <span className="font-display text-sm text-moss-400 leading-none">360</span>
            <sup className="ml-0.5 font-mono text-2xs text-moss-500">°</sup>
          </div>
        )}
      </div>

      {/* Nav groups */}
      <nav className="flex-1 overflow-y-auto px-2 py-4 space-y-6">
        {NAV.map(group => (
          <div key={group.group}>
            {!collapsed && (
              <p className="mb-1.5 px-3 text-2xs font-medium uppercase tracking-widest text-muted">
                {group.group}
              </p>
            )}
            <ul className="space-y-0.5">
              {group.items.map(item => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    className={({ isActive }) => clsx(
                      'group flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-all duration-150',
                      isActive
                        ? 'bg-moss-600/15 text-moss-300 border border-moss-600/25'
                        : 'text-slate-400 hover:bg-navy-700/50 hover:text-slate-200 border border-transparent',
                    )}
                  >
                    {({ isActive }) => (
                      <>
                        <item.icon
                          className={clsx(
                            'h-4 w-4 shrink-0 transition-colors',
                            isActive ? 'text-moss-400' : 'text-slate-500 group-hover:text-slate-300'
                          )}
                        />
                        {!collapsed && (
                          <>
                            <span className="flex-1 truncate">{item.label}</span>
                            {isActive && (
                              <ChevronRight className="h-3 w-3 text-moss-500 opacity-70" />
                            )}
                          </>
                        )}
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      {/* User footer */}
      <div className="border-t border-white/5 p-3">
        {!collapsed ? (
          <div className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-navy-600 border border-white/10">
              <span className="font-mono text-2xs text-slate-300 uppercase">
                {user?.name?.slice(0, 2) ?? 'KR'}
              </span>
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-medium text-slate-200">{user?.name ?? 'KRA User'}</p>
              <span className={clsx(
                'inline-block rounded-full border px-1.5 py-px font-mono text-2xs',
                rb.cls
              )}>
                {rb.label}
              </span>
            </div>
            <button
              onClick={logout}
              title="Sign out"
              className="flex h-6 w-6 items-center justify-center rounded text-slate-500 hover:text-red-400 transition-colors"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        ) : (
          <button
            onClick={logout}
            title="Sign out"
            className="flex h-8 w-8 items-center justify-center rounded text-slate-500 hover:text-red-400 transition-colors"
          >
            <LogOut className="h-4 w-4" />
          </button>
        )}
      </div>
    </aside>
  )
}
