import { useEffect, useState, type FormEvent } from 'react'
import { api, pollTask } from '../lib/api'
import type { ImageItem, WorkerInfo } from '../lib/types'
import { EmptyState, ErrorBox, StatusBadge, fmtTime } from '../components/common'

/** Gambar dari API butuh Authorization; muat sebagai blob URL. */
function AuthImage({ taskId, alt, className }: { taskId: string; alt: string; className?: string }) {
  const [src, setSrc] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    let url: string | null = null
    api
      .imageObjectUrl(taskId)
      .then((u) => {
        if (alive) {
          url = u
          setSrc(u)
        }
      })
      .catch(() => undefined)
    return () => {
      alive = false
      if (url) URL.revokeObjectURL(url)
    }
  }, [taskId])
  if (!src) return <p className="text-sm text-gray-400">Loading image…</p>
  return <img src={src} alt={alt} className={className} />
}

export default function ImagesPage() {
  const [prompt, setPrompt] = useState('')
  const [negativePrompt, setNegativePrompt] = useState('')
  const [model, setModel] = useState('sdxl-base-1.0')
  const [width, setWidth] = useState(1024)
  const [height, setHeight] = useState(1024)
  const [steps, setSteps] = useState(30)
  const [cfg, setCfg] = useState(7)
  const [seed, setSeed] = useState('')
  const [workerId, setWorkerId] = useState('')
  const [workers, setWorkers] = useState<WorkerInfo[]>([])
  const [history, setHistory] = useState<ImageItem[]>([])
  const [currentTaskId, setCurrentTaskId] = useState<string | null>(null)
  const [currentStatus, setCurrentStatus] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function refreshHistory() {
    api.images().then(setHistory).catch(() => undefined)
  }

  useEffect(() => {
    api.workers().then(setWorkers).catch(() => undefined)
    refreshHistory()
  }, [])

  async function onGenerate(e: FormEvent) {
    e.preventDefault()
    if (!prompt.trim() || busy) return
    setError(null)
    setBusy(true)
    setCurrentTaskId(null)
    setCurrentStatus(null)
    try {
      const { task_id } = await api.generateImage({
        prompt: prompt.trim(),
        ...(negativePrompt.trim() ? { negative_prompt: negativePrompt.trim() } : {}),
        model,
        width,
        height,
        steps,
        cfg,
        ...(seed.trim() ? { seed: Number(seed) } : {}),
        ...(workerId ? { worker_id: workerId } : {}),
      })
      setCurrentTaskId(task_id)
      const task = await pollTask(task_id, (t) => setCurrentStatus(t.status))
      const s = (task.status || '').toLowerCase()
      if (['failed', 'error', 'cancelled', 'canceled'].includes(s)) {
        throw new Error(task.error ?? `Generation ${s}`)
      }
      refreshHistory()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Image generation failed')
    } finally {
      setBusy(false)
    }
  }

  const numInput = (label: string, value: number, set: (n: number) => void) => (
    <label className="block text-sm">
      <span className="mb-1 block text-gray-300">{label}</span>
      <input
        type="number"
        className="w-full rounded border border-gray-700 bg-gray-800 px-3 py-2 text-sm outline-none focus:border-sky-500"
        value={value}
        onChange={(e) => set(Number(e.target.value))}
      />
    </label>
  )

  return (
    <div>
      <h1 className="mb-4 text-xl font-bold">Image Generation</h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={onGenerate} className="space-y-4 rounded-lg border border-gray-800 bg-gray-900 p-4">
          <ErrorBox message={error} />
          <label className="block text-sm">
            <span className="mb-1 block text-gray-300">Prompt</span>
            <textarea
              className="w-full rounded border border-gray-700 bg-gray-800 px-3 py-2 text-sm outline-none focus:border-sky-500"
              rows={3}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              required
            />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-gray-300">Negative prompt</span>
            <textarea
              className="w-full rounded border border-gray-700 bg-gray-800 px-3 py-2 text-sm outline-none focus:border-sky-500"
              rows={2}
              value={negativePrompt}
              onChange={(e) => setNegativePrompt(e.target.value)}
            />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-gray-300">Model</span>
            <input
              className="w-full rounded border border-gray-700 bg-gray-800 px-3 py-2 text-sm outline-none focus:border-sky-500"
              value={model}
              onChange={(e) => setModel(e.target.value)}
            />
          </label>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {numInput('Width', width, setWidth)}
            {numInput('Height', height, setHeight)}
            {numInput('Steps', steps, setSteps)}
            {numInput('CFG', cfg, setCfg)}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <label className="block text-sm">
              <span className="mb-1 block text-gray-300">Seed (optional)</span>
              <input
                type="number"
                className="w-full rounded border border-gray-700 bg-gray-800 px-3 py-2 text-sm outline-none focus:border-sky-500"
                value={seed}
                onChange={(e) => setSeed(e.target.value)}
                placeholder="Random"
              />
            </label>
            <label className="block text-sm">
              <span className="mb-1 block text-gray-300">WorkerInfo (optional)</span>
              <select
                className="w-full rounded border border-gray-700 bg-gray-800 px-3 py-2 text-sm"
                value={workerId}
                onChange={(e) => setWorkerId(e.target.value)}
              >
                <option value="">Auto (any)</option>
                {workers.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name} ({w.status})
                  </option>
                ))}
              </select>
            </label>
          </div>
          <button
            type="submit"
            disabled={busy || !prompt.trim()}
            className="rounded bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
          >
            {busy ? 'Generating…' : 'Generate'}
          </button>
        </form>

        <div>
          <h2 className="mb-2 text-sm font-semibold text-gray-400">Result</h2>
          {currentTaskId ? (
            <div className="rounded-lg border border-gray-800 bg-gray-900 p-4">
              <div className="mb-3 flex items-center gap-2 text-sm">
                <span className="text-gray-400">Task {currentTaskId}</span>
                {currentStatus && <StatusBadge status={currentStatus} />}
              </div>
              {currentStatus && ['completed', 'done', 'success'].includes(currentStatus.toLowerCase()) ? (
                <>
                  <AuthImage taskId={currentTaskId} alt={prompt} className="w-full rounded" />
                  <button
                    type="button"
                    onClick={() => api.downloadImage(currentTaskId, `${currentTaskId}.png`).catch(() => undefined)}
                    className="mt-3 inline-block rounded bg-gray-800 px-3 py-2 text-sm text-gray-200 hover:bg-gray-700"
                  >
                    Download
                  </button>
                </>
              ) : (
                <p className="text-sm text-gray-400">
                  {busy ? 'Waiting for the worker…' : 'No image yet.'}
                </p>
              )}
            </div>
          ) : (
            <EmptyState message="No image generated yet." />
          )}
        </div>
      </div>

      <h2 className="mb-2 mt-8 text-sm font-semibold text-gray-400">History</h2>
      {history.length === 0 ? (
        <EmptyState message="No images yet." />
      ) : (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-4">
          {history.map((img) => {
            const id = img.task_id || img.id || ''
            return (
              <div key={id} className="rounded-lg border border-gray-800 bg-gray-900 p-3">
                <AuthImage taskId={id} alt={img.prompt ?? ''} className="w-full rounded" />
                <p className="mt-2 truncate text-sm" title={img.prompt ?? ''}>
                  {img.prompt ?? '—'}
                </p>
                <p className="text-xs text-gray-500">
                  {img.model ?? '—'} · {fmtTime(img.created_at)}
                </p>
                <button
                  type="button"
                  onClick={() => api.downloadImage(id, `${id}.png`).catch(() => undefined)}
                  className="mt-2 inline-block rounded bg-gray-800 px-2 py-1 text-xs text-gray-200 hover:bg-gray-700"
                >
                  Download
                </button>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
