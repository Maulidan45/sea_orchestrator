// Shared API types for the Muse AI Orchestrator control plane.

export interface WorkerInfo {
  id: string
  name: string
  type: string
  status: string
  model?: string | null
  gpu?: string | null
  vram_gb?: number | null
  cpu_cores?: number | null
  ram_gb?: number | null
  disk_gb?: number | null
  current_task?: string | null
  last_heartbeat?: string | null
  endpoint?: string | null
  dispatch_enabled?: boolean
  models?: string[]
  [key: string]: unknown
}

export interface TaskItem {
  id: string
  type: string
  worker_id?: string | null
  worker?: string | null
  model?: string | null
  status: string
  prompt?: string | null
  description?: string | null
  created_at?: string | null
  started_at?: string | null
  finished_at?: string | null
  duration_seconds?: number | null
  retry_count?: number | null
  result?: unknown
  error?: string | null
  [key: string]: unknown
}

export interface ModelInfo {
  name: string
  type?: string | null
  worker_id?: string | null
  worker?: string | null
  status?: string | null
  available?: boolean
  capabilities?: string[]
  [key: string]: unknown
}

export interface LogEntry {
  id?: string | number
  level: string
  source: string
  message: string
  time?: string | null
  created_at?: string | null
  [key: string]: unknown
}

export interface Stats {
  workers?: {
    total?: number
    online?: number
    idle?: number
    busy?: number
    [key: string]: unknown
  }
  gpu_count?: number
  vram_gb?: number
  cpu_cores?: number
  ram_gb?: number
  disk_gb?: number
  tasks?: {
    active?: number
    queued?: number
    completed?: number
    failed?: number
    [key: string]: unknown
  }
  [key: string]: unknown
}

export interface ImageItem {
  task_id: string
  id?: string
  prompt?: string | null
  model?: string | null
  status?: string | null
  created_at?: string | null
  [key: string]: unknown
}
