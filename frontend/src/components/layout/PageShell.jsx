import { useState } from 'react'
import clsx from 'clsx'
import { Sidebar } from './Sidebar'
import { TopBar }  from './TopBar'

/**
 * PageShell — authenticated page wrapper
 *
 * @param {React.ReactNode} children
 * @param {string}          title          - page title in topbar
 * @param {Array}           breadcrumbs    - [{ label, href? }]
 * @param {React.ReactNode} actions        - right-side action buttons
 * @param {boolean}         noPadding      - skip default content padding
 */
export function PageShell({ children, title, subtitle, breadcrumbs, actions, noPadding = false }) {
  const [sidebarOpen,     setSidebarOpen]     = useState(true)
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)

  return (
    <div className="flex h-screen overflow-hidden bg-navy-950">

      {/* Desktop sidebar */}
      <div className="hidden md:flex">
        <Sidebar collapsed={!sidebarOpen} />
      </div>

      {/* Mobile sidebar overlay */}
      {mobileSidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 md:hidden"
          onClick={() => setMobileSidebarOpen(false)}
        >
          <div
            className="absolute left-0 top-0 h-full"
            onClick={e => e.stopPropagation()}
          >
            <Sidebar />
          </div>
        </div>
      )}

      {/* Main content area */}
      <div className="flex flex-1 flex-col overflow-hidden">
        <TopBar
          title={title}
          breadcrumbs={breadcrumbs}
          onMenuToggle={() => setMobileSidebarOpen(o => !o)}
        />

        {/* Page header (title + actions) */}
        {(title || actions) && (
          <div className="flex items-center justify-between border-b border-white/5 px-6 py-3">
            <div>
              {title && (
                <h1 className="font-display text-xl font-normal text-slate-100">{title}</h1>
              )}
              {subtitle && (
                <p className="mt-0.5 text-xs text-muted">{subtitle}</p>
              )}
            </div>
            {actions && (
              <div className="flex items-center gap-2">{actions}</div>
            )}
          </div>
        )}

        {/* Scrollable content */}
        <main
          className={clsx(
            'flex-1 overflow-y-auto animate-fade-in',
            !noPadding && 'p-6'
          )}
        >
          {children}
        </main>
      </div>

      {/* Sidebar collapse toggle (desktop) */}
      <button
        onClick={() => setSidebarOpen(o => !o)}
        title={sidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
        className={clsx(
          'fixed bottom-6 z-30 hidden h-6 w-6 items-center justify-center rounded-full',
          'border border-white/10 bg-navy-700 text-slate-400',
          'hover:bg-navy-600 hover:text-slate-200 transition-all duration-200',
          'md:flex',
          sidebarOpen ? 'left-[228px]' : 'left-[46px]'
        )}
      >
        <span className="text-xs">{sidebarOpen ? '‹' : '›'}</span>
      </button>
    </div>
  )
}
