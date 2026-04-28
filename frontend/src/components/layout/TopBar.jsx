import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import { Search, Bell, HelpCircle, Menu } from 'lucide-react'
import { useAuth } from '../../lib/auth'
import { useI18n } from '../../lib/i18n'

export function TopBar({ onMenuToggle, title, breadcrumbs = [] }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const { lang, setLang } = useI18n()
  const [query, setQuery] = useState('')
  const [searching, setSearching] = useState(false)

  function handleSearch(e) {
    e.preventDefault()
    if (!query.trim()) return
    navigate(`/taxpayers?q=${encodeURIComponent(query.trim())}`)
    setQuery('')
    setSearching(false)
  }

  return (
    <header className="sticky top-0 z-20 flex h-14 items-center gap-4 border-b border-white/5 bg-navy-900/80 px-4 backdrop-blur-sm">
      {/* Mobile menu */}
      <button
        onClick={onMenuToggle}
        className="flex h-8 w-8 items-center justify-center rounded text-slate-500 hover:text-slate-300 transition-colors md:hidden"
      >
        <Menu className="h-4 w-4" />
      </button>

      {/* Breadcrumb / title */}
      <div className="hidden min-w-0 flex-1 md:flex items-center gap-2">
        {breadcrumbs.length > 0 ? (
          <nav className="flex items-center gap-1.5 text-sm">
            {breadcrumbs.map((b, i) => (
              <span key={i} className="flex items-center gap-1.5">
                {i > 0 && <span className="text-muted">/</span>}
                {b.href ? (
                  <button
                    onClick={() => navigate(b.href)}
                    className="text-secondary hover:text-slate-200 transition-colors"
                  >
                    {b.label}
                  </button>
                ) : (
                  <span className="text-slate-200">{b.label}</span>
                )}
              </span>
            ))}
          </nav>
        ) : (
          title && <h1 className="text-sm font-medium text-slate-200">{title}</h1>
        )}
      </div>

      {/* Search */}
      <form
        onSubmit={handleSearch}
        className={clsx(
          'flex items-center gap-2 rounded-md border bg-navy-800/60 px-3 py-1.5 transition-all duration-200',
          searching
            ? 'border-moss-600/50 w-72'
            : 'border-white/8 w-52 hover:border-white/15'
        )}
      >
        <Search className="h-3.5 w-3.5 shrink-0 text-slate-500" />
        <input
          type="text"
          value={query}
          onChange={e => setQuery(e.target.value)}
          onFocus={() => setSearching(true)}
          onBlur={() => setSearching(false)}
          placeholder="Search taxpayer ID, name…"
          className="flex-1 bg-transparent text-xs text-slate-200 placeholder-slate-600 outline-none"
        />
        {query && (
          <kbd className="hidden rounded border border-white/10 px-1 py-0.5 font-mono text-2xs text-muted sm:block">
            ↵
          </kbd>
        )}
      </form>

      {/* Right actions */}
      <div className="flex items-center gap-1">
        <button className="btn-ghost relative h-8 w-8 justify-center p-0" title="Notifications">
          <Bell className="h-4 w-4" />
          <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-moss-400" />
        </button>
        <button className="btn-ghost h-8 w-8 justify-center p-0" title="Help">
          <HelpCircle className="h-4 w-4" />
        </button>

        {/* Language toggle */}
        <div className="ml-1 hidden items-center rounded border border-white/8 bg-navy-800/60 md:flex">
          {['en', 'sw'].map(l => (
            <button
              key={l}
              onClick={() => setLang(l)}
              className={clsx(
                'px-2 py-1 font-mono text-2xs transition-colors first:rounded-l last:rounded-r',
                lang === l
                  ? 'bg-moss-600/25 text-moss-300'
                  : 'text-slate-500 hover:text-slate-300'
              )}
            >
              {l.toUpperCase()}
            </button>
          ))}
        </div>

        {/* Environment badge */}
        <span className="ml-1 hidden rounded border border-yellow-700/40 bg-yellow-950/40 px-2 py-0.5 font-mono text-2xs text-yellow-400 md:block">
          PROTOTYPE
        </span>
      </div>
    </header>
  )
}
