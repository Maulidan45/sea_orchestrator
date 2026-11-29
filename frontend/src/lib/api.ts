// API client: fetch wrapper with Bearer token + JSON error handling.
// Base URL comes from VITE_API_URL; empty means same origin (dev proxy
// forwards /api to the control plane, production serves behind the same host).

import type { ImageItem, LogEntry, ModelInfo, Stats, TaskItem, WorkerInfo } from './types'

export const API_BASE: string = (import.meta.env.VITE_API_URL as string | undefined) ?? ''

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

function getToken(): string | null {
  return localStorage.getItem('muse_token')
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(init.headers as Record<string, string> | undefined),
  }
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers })
  const text = await res.text()
  let data: unknown = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = text
  }
  if (!res.ok) {
    const detail =
      data && typeof data === 'object' && 'detail' in data
        ? String((data as { detail: unknown }).detail)
        : `Request failed (${res.status})`
    throw new ApiError(res.status, detail)
  }
  return data as T
}

export const api = {
  login: (username: string, password: string) =>
    request<{ access_token: string; token_type: string }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  health: () => request<{ status: string; version?: string; time?: string; db?: string }>('/api/health'),
  stats: () => request<Stats>('/api/stats'),
  workers: () => request<WorkerInfo[]>('/api/workers'),
  worker: (id: string) => request<WorkerInfo>(`/api/workers/${encodeURIComponent(id)}`),
  deleteWorker: (id: string) =>
    request<unknown>(`/api/workers/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  patchWorker: (id: string, body: { dispatch_enabled: boolean }) =>
    request<WorkerInfo>(`/api/workers/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  models: () => request<ModelInfo[]>('/api/models'),
  tasks: (params: { status?: string; worker_id?: string; limit?: number } = {}) => {
    const q = new URLSearchParams()
    if (params.status) q.set('status', params.status)
    if (params.worker_id) q.set('worker_id', params.worker_id)
    q.set('limit', String(params.limit ?? 100))
    return request<TaskItem[]>(`/api/tasks?${q.toString()}`)
  },
  task: (id: string) => request<TaskItem>(`/api/tasks/${encodeURIComponent(id)}`),
  cancelTask: (id: string) =>
    request<unknown>(`/api/tasks/${encodeURIComponent(id)}/cancel`, { method: 'POST' }),
  createTask: (body: Record<string, unknown>) =>
    request<{ task_id: string }>('/api/tasks', { method: 'POST', body: JSON.stringify(body) }),
  chat: (body: Record<string, unknown>) =>
    request<{ task_id: string }>('/api/chat', { method: 'POST', body: JSON.stringify(body) }),
  generateImage: (body: Record<string, unknown>) =>
    request<{ task_id: string }>('/api/images/generate', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  images: () => request<ImageItem[]>('/api/images'),
  // Gambar diambil lewat fetch ber-auth (endpoint butuh admin), lalu
  // dipakai sebagai blob URL — JANGAN pakai <img src> langsung ke API.
  imageBlob: async (taskId: string): Promise<Blob> => {
    const token = getToken()
    const res = await fetch(`${API_BASE}/api/images/${encodeURIComponent(taskId)}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!res.ok) {
      let detail = `Request failed (${res.status})`
      try {
        const d: unknown = await res.json()
        if (d && typeof d === 'object' && 'detail' in d) detail = String(d.detail)
      } catch {
        /* abaikan */
      }
      throw new ApiError(res.status, detail)
    }
    return res.blob()
  },
  imageObjectUrl: async (taskId: string): Promise<string> =>
    URL.createObjectURL(await api.imageBlob(taskId)),
  downloadImage: async (taskId: string, filename: string): Promise<void> => {
    const url = await api.imageObjectUrl(taskId)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  },
  result: (taskId: string) => request<unknown>(`/api/results/${encodeURIComponent(taskId)}`),
  logs: (params: { level?: string; source?: string; limit?: number } = {}) => {
    const q = new URLSearchParams()
    if (params.level) q.set('level', params.level)
    if (params.source) q.set('source', params.source)
    q.set('limit', String(params.limit ?? 200))
    return request<LogEntry[]>(`/api/logs?${q.toString()}`)
  },
}

/** Poll a task until it reaches a terminal state (or timeout). */
export async function pollTask(
  taskId: string,
  onUpdate: (t: TaskItem) => void,
  opts: { intervalMs?: number; timeoutMs?: number } = {},
): Promise<TaskItem> {
  const intervalMs = opts.intervalMs ?? 2000
  const timeoutMs = opts.timeoutMs ?? 10 * 60 * 1000
  const started = Date.now()
  for (;;) {
    const task = await api.task(taskId)
    onUpdate(task)
    const s = (task.status || '').toLowerCase()
    if (['completed', 'done', 'success', 'failed', 'error', 'cancelled', 'canceled'].includes(s)) {
      return task
    }
    if (Date.now() - started > timeoutMs) throw new Error('Polling timed out')
    await new Promise((r) => setTimeout(r, intervalMs))
  }
}
