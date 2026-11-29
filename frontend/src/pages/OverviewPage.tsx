import { useEffect, useState } from 'react'
import { api, ApiError } from '../lib/api'
import type { Stats } from '../lib/types'
import { EmptyState } from '../components/common'

function Card({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-gray-800 bg-gray-900 p-4">
      <p className="text-xs uppercase tracking-wide text-gray-500">{label}</p>
      <p className="mt-1 text-2xl font-bold">{value}</p>
    </div>
  )
}

export default function OverviewPage() {
  const [stats, setStats] = useState<Stats | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api
      .stats()
      .then(setStats)
      .catch((err: unknown) => {
        if (err instanceof ApiError) setError(err.message)
        else if (err instanceof TypeError) setError('Not connected')
        else setError(err instanceof Error ? err.message : 'Not connected')
      })
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <p className="text-sm text-gray-400">Loading…</p>
  if (error || !stats) {
    return (
      <div>
        <h1 className="mb-4 text-xl font-bold">Overview</h1>
        <EmptyState message={error === 'Not connected' ? 'Not connected' : error ?? 'Not connected'} />
        <p className="mt-3 text-sm text-gray-400">
          The control-plane API could not be reached. Check that the API is running and
          VITE_API_URL is set correctly.
        </p>
      </div>
    )
  }

  const w = stats.workers ?? {}
  const t = stats.tasks ?? {}
  const num = (v: unknown) => (typeof v === 'number' ? String(v) : '—')

  return (
    <div>
      <h1 className="mb-4 text-xl font-bold">Overview</h1>
      <h2 className="mb-2 text-sm font-semibold text-gray-400">Workers</h2>
      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Card label="Total workers" value={num(w.total)} />
        <Card label="Online" value={num(w.online)} />
        <Card label="Idle" value={num(w.idle)} />
        <Card label="Busy" value={num(w.busy)} />
      </div>
      <h2 className="mb-2 text-sm font-semibold text-gray-400">Aggregate resources</h2>
      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Card label="GPUs" value={num(stats.gpu_count)} />
        <Card label="VRAM (GB)" value={num(stats.vram_gb)} />
        <Card label="CPU cores" value={num(stats.cpu_cores)} />
        <Card label="RAM (GB)" value={num(stats.ram_gb)} />
        <Card label="Disk (GB)" value={num(stats.disk_gb)} />
      </div>
      <h2 className="mb-2 text-sm font-semibold text-gray-400">Tasks</h2>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Card label="Active" value={num(t.active)} />
        <Card label="Queued" value={num(t.queued)} />
        <Card label="Completed" value={num(t.completed)} />
        <Card label="Failed" value={num(t.failed)} />
      </div>
    </div>
  )
}
