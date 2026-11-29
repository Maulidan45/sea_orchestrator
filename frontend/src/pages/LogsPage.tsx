import { useCallback, useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { LogEntry } from '../lib/types'
import { EmptyState, ErrorBox, fmtTime } from '../components/common'

const LEVELS = ['', 'debug', 'info', 'warning', 'warn', 'error', 'critical']

function levelColor(level: string): string {
  switch (level.toLowerCase()) {
    case 'error':
    case 'critical':
      return 'bg-red-900 text-red-300'
    case 'warning':
    case 'warn':
      return 'bg-amber-900 text-amber-300'
    case 'info':
      return 'bg-sky-900 text-sky-300'
    default:
      return 'bg-gray-800 text-gray-300'
  }
}

export default function LogsPage() {
  const [logs, setLogs] = useState<LogEntry[]>([])
  const [level, setLevel] = useState('')
  const [source, setSource] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const load = useCallback(() => {
    setError(null)
    api
      .logs({ level: level || undefined, source: source || undefined, limit: 200 })
      .then(setLogs)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed to load logs'))
      .finally(() => setLoading(false))
  }, [level, source])

  useEffect(() => {
    load()
  }, [load])

  if (loading) return <p className="text-sm text-gray-400">Loading…</p>

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-bold">Logs</h1>
        <label className="flex items-center gap-2 text-sm">
          Level
          <select
            className="rounded border border-gray-700 bg-gray-800 px-2 py-1.5 text-sm"
            value={level}
            onChange={(e) => setLevel(e.target.value)}
          >
            {LEVELS.map((l) => (
              <option key={l} value={l}>
                {l === '' ? 'All' : l}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm">
          Source
          <input
            className="rounded border border-gray-700 bg-gray-800 px-2 py-1.5 text-sm outline-none focus:border-sky-500"
            placeholder="Filter by source…"
            value={source}
            onChange={(e) => setSource(e.target.value)}
          />
        </label>
        <button
          onClick={load}
          className="rounded bg-gray-800 px-3 py-1.5 text-sm text-gray-200 hover:bg-gray-700"
        >
          Refresh
        </button>
      </div>
      <ErrorBox message={error} />

      {logs.length === 0 ? (
        <div className="mt-4">
          <EmptyState message="No logs yet" />
        </div>
      ) : (
        <div className="mt-4 overflow-x-auto rounded-lg border border-gray-800">
          <table className="w-full min-w-[700px] text-left text-sm">
            <thead className="bg-gray-900 text-gray-400">
              <tr>
                {['Level', 'Source', 'Message', 'Time'].map((h) => (
                  <th key={h} className="px-3 py-2 font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {logs.map((log, i) => (
                <tr key={String(log.id ?? i)} className="border-t border-gray-800">
                  <td className="px-3 py-2">
                    <span
                      className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${levelColor(log.level)}`}
                    >
                      {log.level}
                    </span>
                  </td>
                  <td className="px-3 py-2">{log.source}</td>
                  <td className="break-words px-3 py-2">{log.message}</td>
                  <td className="whitespace-nowrap px-3 py-2">{fmtTime(log.time ?? log.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
