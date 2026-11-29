import { useCallback, useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { TaskItem } from '../lib/types'
import { EmptyState, ErrorBox, StatusBadge, fmtDuration, fmtTime } from '../components/common'

const STATUSES = ['', 'queued', 'running', 'active', 'completed', 'failed', 'cancelled']

export default function TasksPage() {
  const [tasks, setTasks] = useState<TaskItem[]>([])
  const [statusFilter, setStatusFilter] = useState('')
  const [selected, setSelected] = useState<TaskItem | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const load = useCallback(() => {
    setError(null)
    api
      .tasks({ status: statusFilter || undefined, limit: 100 })
      .then(setTasks)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed to load tasks'))
      .finally(() => setLoading(false))
  }, [statusFilter])

  useEffect(() => {
    load()
  }, [load])

  async function openDetail(t: TaskItem) {
    try {
      setSelected(await api.task(t.id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load task detail')
    }
  }

  async function cancelTask(id: string) {
    try {
      await api.cancelTask(id)
      load()
      if (selected?.id === id) setSelected(await api.task(id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to cancel task')
    }
  }

  if (loading) return <p className="text-sm text-gray-400">Loading…</p>

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-bold">Task Manager</h1>
        <label className="flex items-center gap-2 text-sm">
          Status
          <select
            className="rounded border border-gray-700 bg-gray-800 px-2 py-1.5 text-sm"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s === '' ? 'All' : s}
              </option>
            ))}
          </select>
        </label>
        <button
          onClick={load}
          className="rounded bg-gray-800 px-3 py-1.5 text-sm text-gray-200 hover:bg-gray-700"
        >
          Refresh
        </button>
      </div>
      <ErrorBox message={error} />

      {tasks.length === 0 ? (
        <div className="mt-4">
          <EmptyState message="No tasks yet" />
        </div>
      ) : (
        <div className="mt-4 overflow-x-auto rounded-lg border border-gray-800">
          <table className="w-full min-w-[1000px] text-left text-sm">
            <thead className="bg-gray-900 text-gray-400">
              <tr>
                {['ID', 'Type', 'Worker', 'Model', 'Status', 'Prompt', 'Created', 'Started', 'Finished', 'Duration', 'Retry'].map(
                  (h) => (
                    <th key={h} className="px-3 py-2 font-medium">
                      {h}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {tasks.map((t) => (
                <tr
                  key={t.id}
                  onClick={() => openDetail(t)}
                  className="cursor-pointer border-t border-gray-800 hover:bg-gray-900"
                >
                  <td className="px-3 py-2 font-mono text-xs">{t.id}</td>
                  <td className="px-3 py-2">{t.type}</td>
                  <td className="px-3 py-2">{t.worker_id ?? t.worker ?? '—'}</td>
                  <td className="px-3 py-2">{t.model ?? '—'}</td>
                  <td className="px-3 py-2">
                    <StatusBadge status={t.status} />
                  </td>
                  <td className="max-w-[240px] truncate px-3 py-2">
                    {t.prompt ?? t.description ?? '—'}
                  </td>
                  <td className="px-3 py-2">{fmtTime(t.created_at)}</td>
                  <td className="px-3 py-2">{fmtTime(t.started_at)}</td>
                  <td className="px-3 py-2">{fmtTime(t.finished_at)}</td>
                  <td className="px-3 py-2">{fmtDuration(t.duration_seconds)}</td>
                  <td className="px-3 py-2">{t.retry_count ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selected && (
        <div className="mt-6 rounded-lg border border-gray-800 bg-gray-900 p-4">
          <h2 className="mb-3 text-lg font-semibold">
            Task <span className="font-mono text-sm text-gray-500">{selected.id}</span>
          </h2>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm md:grid-cols-3">
            <div><dt className="text-gray-500">Type</dt><dd>{selected.type}</dd></div>
            <div><dt className="text-gray-500">Status</dt><dd><StatusBadge status={selected.status} /></dd></div>
            <div><dt className="text-gray-500">Model</dt><dd>{selected.model ?? '—'}</dd></div>
            <div><dt className="text-gray-500">Worker</dt><dd>{selected.worker_id ?? selected.worker ?? '—'}</dd></div>
            <div><dt className="text-gray-500">Created</dt><dd>{fmtTime(selected.created_at)}</dd></div>
            <div><dt className="text-gray-500">Started</dt><dd>{fmtTime(selected.started_at)}</dd></div>
            <div><dt className="text-gray-500">Finished</dt><dd>{fmtTime(selected.finished_at)}</dd></div>
            <div><dt className="text-gray-500">Duration</dt><dd>{fmtDuration(selected.duration_seconds)}</dd></div>
            <div><dt className="text-gray-500">Retries</dt><dd>{selected.retry_count ?? 0}</dd></div>
          </dl>
          {(selected.prompt || selected.description) && (
            <p className="mt-3 whitespace-pre-wrap text-sm">
              <span className="text-gray-500">Prompt: </span>
              {selected.prompt ?? selected.description}
            </p>
          )}
          {selected.error && (
            <p className="mt-3 rounded border border-red-800 bg-red-950/60 px-3 py-2 text-sm text-red-300">
              {selected.error}
            </p>
          )}
          {selected.result != null && (
            <pre className="mt-3 overflow-x-auto rounded bg-gray-950 p-3 text-xs">
              {typeof selected.result === 'string'
                ? selected.result
                : JSON.stringify(selected.result, null, 2)}
            </pre>
          )}
          <div className="mt-4 flex gap-2">
            {['queued', 'running', 'active', 'pending'].includes(
              (selected.status || '').toLowerCase(),
            ) && (
              <button
                onClick={() => cancelTask(selected.id)}
                className="rounded bg-red-800 px-3 py-1.5 text-sm text-white hover:bg-red-700"
              >
                Cancel task
              </button>
            )}
            <button
              onClick={() => setSelected(null)}
              className="rounded bg-gray-800 px-3 py-1.5 text-sm text-gray-200 hover:bg-gray-700"
            >
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
