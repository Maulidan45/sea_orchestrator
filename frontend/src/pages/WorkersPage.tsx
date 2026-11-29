import { useCallback, useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { WorkerInfo } from '../lib/types'
import { EmptyState, ErrorBox, StatusBadge, fmtTime } from '../components/common'

export default function WorkersPage() {
  const [workers, setWorkers] = useState<WorkerInfo[]>([])
  const [selected, setSelected] = useState<WorkerInfo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const load = useCallback(() => {
    setError(null)
    api
      .workers()
      .then(setWorkers)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed to load workers'))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function toggleDispatch(w: WorkerInfo) {
    try {
      const updated = await api.patchWorker(w.id, {
        dispatch_enabled: !(w.dispatch_enabled ?? true),
      })
      setWorkers((prev) => prev.map((x) => (x.id === w.id ? updated : x)))
      if (selected?.id === w.id) setSelected(updated)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update worker')
    }
  }

  async function removeWorker(w: WorkerInfo) {
    if (!window.confirm(`Remove worker registration "${w.name}"?`)) return
    try {
      await api.deleteWorker(w.id)
      setWorkers((prev) => prev.filter((x) => x.id !== w.id))
      if (selected?.id === w.id) setSelected(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete worker')
    }
  }

  async function openDetail(w: WorkerInfo) {
    try {
      setSelected(await api.worker(w.id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load worker detail')
    }
  }

  if (loading) return <p className="text-sm text-gray-400">Loading…</p>

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Workers</h1>
        <button
          onClick={load}
          className="rounded bg-gray-800 px-3 py-1.5 text-sm text-gray-200 hover:bg-gray-700"
        >
          Refresh
        </button>
      </div>
      <ErrorBox message={error} />

      {workers.length === 0 ? (
        <div className="mt-4">
          <EmptyState message="No workers registered" />
        </div>
      ) : (
        <div className="mt-4 overflow-x-auto rounded-lg border border-gray-800">
          <table className="w-full min-w-[900px] text-left text-sm">
            <thead className="bg-gray-900 text-gray-400">
              <tr>
                {['ID', 'Name', 'Type', 'Status', 'Model', 'GPU', 'VRAM', 'CPU', 'RAM', 'Current task', 'Last heartbeat'].map(
                  (h) => (
                    <th key={h} className="px-3 py-2 font-medium">
                      {h}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {workers.map((w) => (
                <tr
                  key={w.id}
                  onClick={() => openDetail(w)}
                  className="cursor-pointer border-t border-gray-800 hover:bg-gray-900"
                >
                  <td className="px-3 py-2 font-mono text-xs">{w.id}</td>
                  <td className="px-3 py-2">{w.name}</td>
                  <td className="px-3 py-2">{w.type}</td>
                  <td className="px-3 py-2">
                    <StatusBadge status={w.status} />
                  </td>
                  <td className="px-3 py-2">{w.model ?? '—'}</td>
                  <td className="px-3 py-2">{w.gpu ?? '—'}</td>
                  <td className="px-3 py-2">{w.vram_gb != null ? `${w.vram_gb} GB` : '—'}</td>
                  <td className="px-3 py-2">{w.cpu_cores ?? '—'}</td>
                  <td className="px-3 py-2">{w.ram_gb != null ? `${w.ram_gb} GB` : '—'}</td>
                  <td className="max-w-[200px] truncate px-3 py-2">{w.current_task ?? '—'}</td>
                  <td className="px-3 py-2">{fmtTime(w.last_heartbeat)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selected && (
        <div className="mt-6 rounded-lg border border-gray-800 bg-gray-900 p-4">
          <h2 className="mb-3 text-lg font-semibold">
            {selected.name} <span className="font-mono text-sm text-gray-500">{selected.id}</span>
          </h2>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm md:grid-cols-3">
            <div><dt className="text-gray-500">Type</dt><dd>{selected.type}</dd></div>
            <div><dt className="text-gray-500">Status</dt><dd><StatusBadge status={selected.status} /></dd></div>
            <div><dt className="text-gray-500">Model</dt><dd>{selected.model ?? '—'}</dd></div>
            <div><dt className="text-gray-500">GPU</dt><dd>{selected.gpu ?? '—'}</dd></div>
            <div><dt className="text-gray-500">VRAM</dt><dd>{selected.vram_gb != null ? `${selected.vram_gb} GB` : '—'}</dd></div>
            <div><dt className="text-gray-500">CPU cores</dt><dd>{selected.cpu_cores ?? '—'}</dd></div>
            <div><dt className="text-gray-500">RAM</dt><dd>{selected.ram_gb != null ? `${selected.ram_gb} GB` : '—'}</dd></div>
            <div><dt className="text-gray-500">Disk</dt><dd>{selected.disk_gb != null ? `${selected.disk_gb} GB` : '—'}</dd></div>
            <div><dt className="text-gray-500">Endpoint</dt><dd className="break-all">{selected.endpoint ?? '—'}</dd></div>
            <div><dt className="text-gray-500">Current task</dt><dd>{selected.current_task ?? '—'}</dd></div>
            <div><dt className="text-gray-500">Last heartbeat</dt><dd>{fmtTime(selected.last_heartbeat)}</dd></div>
            <div><dt className="text-gray-500">Dispatch enabled</dt><dd>{selected.dispatch_enabled == null ? '—' : String(selected.dispatch_enabled)}</dd></div>
          </dl>
          {selected.models && selected.models.length > 0 && (
            <p className="mt-3 text-sm">
              <span className="text-gray-500">Models: </span>
              {selected.models.join(', ')}
            </p>
          )}
          <div className="mt-4 flex gap-2">
            <button
              onClick={() => toggleDispatch(selected)}
              className="rounded bg-sky-600 px-3 py-1.5 text-sm text-white hover:bg-sky-500"
            >
              {selected.dispatch_enabled === false ? 'Enable dispatch' : 'Disable dispatch'}
            </button>
            <button
              onClick={() => removeWorker(selected)}
              className="rounded bg-red-800 px-3 py-1.5 text-sm text-white hover:bg-red-700"
            >
              Delete registration
            </button>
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
