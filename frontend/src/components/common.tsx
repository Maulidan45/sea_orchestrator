export function ErrorBox({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <div className="rounded border border-red-800 bg-red-950/60 px-4 py-3 text-sm text-red-300">
      {message}
    </div>
  )
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="rounded border border-dashed border-gray-700 px-4 py-10 text-center text-sm text-gray-400">
      {message}
    </div>
  )
}

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase()
  const color =
    s === 'online' || s === 'completed' || s === 'done' || s === 'success' || s === 'idle'
      ? 'bg-emerald-900 text-emerald-300'
      : s === 'busy' || s === 'running' || s === 'active'
        ? 'bg-sky-900 text-sky-300'
        : s === 'failed' || s === 'error' || s === 'offline'
          ? 'bg-red-900 text-red-300'
          : s === 'queued' || s === 'pending'
            ? 'bg-amber-900 text-amber-300'
            : 'bg-gray-800 text-gray-300'
  return (
    <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${color}`}>
      {status}
    </span>
  )
}

export function fmtTime(value?: string | null): string {
  if (!value) return '—'
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString()
}

export function fmtDuration(seconds?: number | null): string {
  if (seconds == null) return '—'
  if (seconds < 60) return `${seconds.toFixed(1)}s`
  const m = Math.floor(seconds / 60)
  return `${m}m ${(seconds % 60).toFixed(0)}s`
}
