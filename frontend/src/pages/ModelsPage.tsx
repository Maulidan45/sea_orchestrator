import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { ModelInfo } from '../lib/types'
import { EmptyState, ErrorBox, StatusBadge } from '../components/common'

export default function ModelsPage() {
  const [models, setModels] = useState<ModelInfo[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api
      .models()
      .then(setModels)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed to load models'))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <p className="text-sm text-gray-400">Loading…</p>

  return (
    <div>
      <h1 className="mb-4 text-xl font-bold">Model Manager</h1>
      <ErrorBox message={error} />
      <p className="mb-4 text-sm text-gray-400">
        A model is shown as available only when an online worker reports it.
      </p>
      {models.length === 0 ? (
        <EmptyState message="No models reported by any worker" />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-gray-800">
          <table className="w-full min-w-[700px] text-left text-sm">
            <thead className="bg-gray-900 text-gray-400">
              <tr>
                {['Name', 'Type', 'Worker', 'Status', 'Available', 'Capabilities'].map((h) => (
                  <th key={h} className="px-3 py-2 font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {models.map((m) => (
                <tr key={`${m.name}-${m.worker_id ?? m.worker ?? ''}`} className="border-t border-gray-800">
                  <td className="px-3 py-2 font-medium">{m.name}</td>
                  <td className="px-3 py-2">{m.type ?? '—'}</td>
                  <td className="px-3 py-2">{m.worker_id ?? m.worker ?? '—'}</td>
                  <td className="px-3 py-2">
                    {m.status ? <StatusBadge status={m.status} /> : '—'}
                  </td>
                  <td className="px-3 py-2">
                    {m.available ? (
                      <span className="rounded-full bg-emerald-900 px-2 py-0.5 text-xs text-emerald-300">
                        Yes
                      </span>
                    ) : (
                      <span className="rounded-full bg-gray-800 px-2 py-0.5 text-xs text-gray-400">
                        No
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    {m.capabilities && m.capabilities.length > 0 ? m.capabilities.join(', ') : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
