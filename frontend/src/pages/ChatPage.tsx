import { useEffect, useState, type FormEvent } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { api, pollTask } from '../lib/api'
import type { ModelInfo, TaskItem, WorkerInfo } from '../lib/types'
import { EmptyState, ErrorBox } from '../components/common'

interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

interface Conversation {
  id: string
  title: string
  messages: ChatMessage[]
}

const STORAGE_KEY = 'muse_chat_conversations'

function loadConversations(): Conversation[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    return raw ? (JSON.parse(raw) as Conversation[]) : []
  } catch {
    return []
  }
}

function extractAnswer(task: TaskItem): string {
  const r = task.result
  if (typeof r === 'string') return r
  if (r && typeof r === 'object') {
    const o = r as Record<string, unknown>
    if (typeof o.content === 'string') return o.content
    if (typeof o.text === 'string') return o.text
    if (typeof o.answer === 'string') return o.answer
    if (Array.isArray(o.choices)) {
      const first = o.choices[0] as Record<string, unknown> | undefined
      if (first && typeof first.message === 'object' && first.message) {
        const m = first.message as Record<string, unknown>
        if (typeof m.content === 'string') return m.content
      }
      if (first && typeof first.text === 'string') return first.text
    }
  }
  return task.error ?? 'No response returned.'
}

export default function ChatPage() {
  const [conversations, setConversations] = useState<Conversation[]>(loadConversations)
  const [activeId, setActiveId] = useState<string | null>(null)
  const [models, setModels] = useState<ModelInfo[]>([])
  const [workers, setWorkers] = useState<WorkerInfo[]>([])
  const [model, setModel] = useState('')
  const [workerId, setWorkerId] = useState('')
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null)

  const active = conversations.find((c) => c.id === activeId) ?? null

  useEffect(() => {
    api.models().then((m) => {
      setModels(m)
      if (m.length > 0) setModel(m[0].name)
    }).catch(() => undefined)
    api.workers().then(setWorkers).catch(() => undefined)
  }, [])

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations))
  }, [conversations])

  function newConversation() {
    const conv: Conversation = {
      id: `conv-${Date.now()}`,
      title: 'New conversation',
      messages: [],
    }
    setConversations((prev) => [conv, ...prev])
    setActiveId(conv.id)
  }

  function updateConversation(id: string, fn: (c: Conversation) => Conversation) {
    setConversations((prev) => prev.map((c) => (c.id === id ? fn(c) : c)))
  }

  async function onSend(e: FormEvent) {
    e.preventDefault()
    const prompt = input.trim()
    if (!prompt || busy) return
    if (!model) {
      setError('No model selected. No models are available.')
      return
    }
    setError(null)
    let convId = activeId
    if (!convId) {
      const conv: Conversation = {
        id: `conv-${Date.now()}`,
        title: prompt.slice(0, 40),
        messages: [],
      }
      setConversations((prev) => [conv, ...prev])
      setActiveId(conv.id)
      convId = conv.id
    }
    const history: ChatMessage[] = active?.messages ?? []
    const userMsg: ChatMessage = { role: 'user', content: prompt }
    updateConversation(convId, (c) => ({
      ...c,
      title: c.messages.length === 0 ? prompt.slice(0, 40) : c.title,
      messages: [...c.messages, userMsg],
    }))
    setInput('')
    setBusy(true)
    try {
      const { task_id } = await api.chat({
        model,
        ...(workerId ? { worker_id: workerId } : {}),
        messages: [...history, userMsg],
      })
      const task = await pollTask(task_id, () => undefined)
      const s = (task.status || '').toLowerCase()
      if (['failed', 'error', 'cancelled', 'canceled'].includes(s)) {
        throw new Error(task.error ?? `Task ${s}`)
      }
      const answer = extractAnswer(task)
      updateConversation(convId, (c) => ({
        ...c,
        messages: [...c.messages, { role: 'assistant', content: answer }],
      }))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Chat request failed')
    } finally {
      setBusy(false)
    }
  }

  async function copyText(text: string, idx: number) {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedIdx(idx)
      setTimeout(() => setCopiedIdx(null), 1500)
    } catch {
      setError('Copy failed — clipboard unavailable.')
    }
  }

  return (
    <div className="flex flex-col gap-4 lg:flex-row">
      <aside className="w-full shrink-0 lg:w-56">
        <div className="flex gap-2">
          <button
            onClick={newConversation}
            className="flex-1 rounded bg-sky-600 px-3 py-2 text-sm font-medium text-white hover:bg-sky-500"
          >
            New conversation
          </button>
          <button
            onClick={() => {
              setConversations([])
              setActiveId(null)
            }}
            className="rounded bg-gray-800 px-3 py-2 text-sm text-gray-200 hover:bg-gray-700"
          >
            Clear
          </button>
        </div>
        <div className="mt-3 space-y-1">
          {conversations.length === 0 && (
            <p className="text-sm text-gray-500">No conversations yet.</p>
          )}
          {conversations.map((c) => (
            <button
              key={c.id}
              onClick={() => setActiveId(c.id)}
              className={`block w-full truncate rounded px-3 py-2 text-left text-sm ${
                c.id === activeId ? 'bg-gray-800 text-white' : 'text-gray-300 hover:bg-gray-900'
              }`}
            >
              {c.title}
            </button>
          ))}
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        <h1 className="mb-4 text-xl font-bold">AI Chat</h1>
        <div className="mb-4 flex flex-wrap gap-3">
          <label className="flex items-center gap-2 text-sm">
            Model
            <select
              className="rounded border border-gray-700 bg-gray-800 px-2 py-1.5 text-sm"
              value={model}
              onChange={(e) => setModel(e.target.value)}
            >
              {models.length === 0 && <option value="">No models available</option>}
              {models.map((m) => (
                <option key={m.name} value={m.name}>
                  {m.name}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm">
            WorkerInfo
            <select
              className="rounded border border-gray-700 bg-gray-800 px-2 py-1.5 text-sm"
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
        <ErrorBox message={error} />

        <div className="mt-4 space-y-4">
          {!active || active.messages.length === 0 ? (
            <EmptyState message="No messages yet. Send a prompt to start." />
          ) : (
            active.messages.map((m, i) => (
              <div
                key={i}
                className={`rounded-lg border p-4 ${
                  m.role === 'user'
                    ? 'border-sky-900 bg-sky-950/40'
                    : 'border-gray-800 bg-gray-900'
                }`}
              >
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wide text-gray-400">
                    {m.role}
                  </span>
                  {m.role === 'assistant' && (
                    <button
                      onClick={() => copyText(m.content, i)}
                      className="rounded bg-gray-800 px-2 py-1 text-xs text-gray-200 hover:bg-gray-700"
                    >
                      {copiedIdx === i ? 'Copied' : 'Copy'}
                    </button>
                  )}
                </div>
                {m.role === 'assistant' ? (
                  <div className="markdown-body text-sm">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                  </div>
                ) : (
                  <p className="whitespace-pre-wrap text-sm">{m.content}</p>
                )}
              </div>
            ))
          )}
          {busy && <p className="text-sm text-gray-400">Generating…</p>}
        </div>

        <form onSubmit={onSend} className="mt-4 flex gap-2">
          <input
            className="min-w-0 flex-1 rounded border border-gray-700 bg-gray-800 px-3 py-2 text-sm outline-none focus:border-sky-500"
            placeholder="Type your prompt…"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={busy}
          />
          <button
            type="submit"
            disabled={busy || !input.trim()}
            className="rounded bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
          >
            Send
          </button>
        </form>
      </div>
    </div>
  )
}
