import { useState, useMemo } from 'react'
import clsx from 'clsx'
import { ChevronUp, ChevronDown, ChevronsUpDown } from 'lucide-react'
import { Spinner, EmptyState, Skeleton } from './primitives'

/**
 * DataTable
 *
 * @param {Array}    columns   - [{ key, label, render?, sortable?, width?, align? }]
 * @param {Array}    data      - array of row objects
 * @param {boolean}  loading
 * @param {string}   emptyMsg
 * @param {function} onRowClick
 * @param {string}   className
 * @param {number}   pageSize  - rows per page (0 = no pagination)
 */
export function DataTable({
  columns     = [],
  data        = [],
  loading     = false,
  emptyMsg    = 'No records found',
  onRowClick,
  className,
  pageSize    = 25,
  rowKey      = 'id',
}) {
  const [sortKey, setSortKey]   = useState(null)
  const [sortDir, setSortDir]   = useState('asc')
  const [page, setPage]         = useState(0)

  const sorted = useMemo(() => {
    if (!sortKey) return data
    return [...data].sort((a, b) => {
      const av = a[sortKey], bv = b[sortKey]
      if (av == null) return 1
      if (bv == null) return -1
      const cmp = typeof av === 'number' ? av - bv : String(av).localeCompare(String(bv))
      return sortDir === 'asc' ? cmp : -cmp
    })
  }, [data, sortKey, sortDir])

  const paginated = useMemo(() => {
    if (!pageSize) return sorted
    return sorted.slice(page * pageSize, (page + 1) * pageSize)
  }, [sorted, page, pageSize])

  const totalPages = pageSize ? Math.ceil(data.length / pageSize) : 1

  function handleSort(key) {
    if (sortKey === key) setSortDir(d => d === 'asc' ? 'desc' : 'asc')
    else { setSortKey(key); setSortDir('asc') }
    setPage(0)
  }

  function SortIcon({ col }) {
    if (!col.sortable) return null
    if (sortKey !== col.key) return <ChevronsUpDown className="h-3 w-3 opacity-30" />
    return sortDir === 'asc'
      ? <ChevronUp   className="h-3 w-3 text-moss-400" />
      : <ChevronDown className="h-3 w-3 text-moss-400" />
  }

  return (
    <div className={clsx('flex flex-col', className)}>
      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              {columns.map(col => (
                <th
                  key={col.key}
                  style={{ width: col.width }}
                  className={clsx(
                    col.sortable && 'cursor-pointer select-none hover:text-slate-300 transition-colors',
                    col.align === 'right'  && 'text-right',
                    col.align === 'center' && 'text-center',
                  )}
                  onClick={() => col.sortable && handleSort(col.key)}
                >
                  <span className="inline-flex items-center gap-1">
                    {col.label}
                    <SortIcon col={col} />
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading ? (
              Array.from({ length: 6 }).map((_, i) => (
                <tr key={i}>
                  {columns.map(col => (
                    <td key={col.key}>
                      <Skeleton className="h-3.5 w-full max-w-xs rounded" />
                    </td>
                  ))}
                </tr>
              ))
            ) : paginated.length === 0 ? (
              <tr>
                <td colSpan={columns.length}>
                  <EmptyState title={emptyMsg} className="py-10" />
                </td>
              </tr>
            ) : (
              paginated.map((row, idx) => (
                <tr
                  key={row[rowKey] ?? idx}
                  onClick={() => onRowClick?.(row)}
                  className={clsx(onRowClick && 'cursor-pointer')}
                >
                  {columns.map(col => (
                    <td
                      key={col.key}
                      className={clsx(
                        col.align === 'right'  && 'text-right',
                        col.align === 'center' && 'text-center',
                        col.mono && 'font-mono text-xs',
                      )}
                    >
                      {col.render ? col.render(row[col.key], row) : (row[col.key] ?? '—')}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {pageSize > 0 && data.length > pageSize && (
        <div className="flex items-center justify-between border-t border-white/5 px-4 py-3">
          <span className="text-xs text-muted">
            Showing {page * pageSize + 1}–{Math.min((page + 1) * pageSize, data.length)} of{' '}
            <span className="font-mono text-slate-300">{data.length.toLocaleString()}</span>
          </span>
          <div className="flex gap-1">
            <button
              className="btn-ghost px-2 py-1 text-xs disabled:opacity-30"
              onClick={() => setPage(p => Math.max(0, p - 1))}
              disabled={page === 0}
            >
              ← Prev
            </button>
            <span className="flex items-center px-2 font-mono text-xs text-secondary">
              {page + 1} / {totalPages}
            </span>
            <button
              className="btn-ghost px-2 py-1 text-xs disabled:opacity-30"
              onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))}
              disabled={page >= totalPages - 1}
            >
              Next →
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
