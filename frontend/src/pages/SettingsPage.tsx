import { useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { API_BASE, api } from '../lib/api'
import { useEffect, useState } from 'react'

export default function SettingsPage() {
  const { username, logout } = useAuth()
  const navigate = useNavigate()
  const [version, setVersion] = useState<string | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)

  useEffect(() => {
    api
      .health()
      .then((h) => setVersion(h.version ?? null))
      .catch((err: unknown) =>
        setHealthError(err instanceof Error ? err.message : 'Health check failed'),
      )
  }, [])

  function handleLogout() {
    logout()
    navigate('/login')
  }

  return (
    <div>
      <h1 className="mb-4 text-xl font-bold">Settings</h1>
      <div className="max-w-xl space-y-4">
        <section className="rounded-lg border border-gray-800 bg-gray-900 p-4">
          <h2 className="mb-2 font-semibold">API connection</h2>
          <dl className="space-y-1 text-sm">
            <div className="flex justify-between gap-4">
              <dt className="text-gray-500">API base URL</dt>
              <dd className="break-all">{API_BASE || '(same origin — /api)'}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-gray-500">Control-plane version</dt>
              <dd>{version ?? healthError ?? '—'}</dd>
            </div>
          </dl>
        </section>

        <section className="rounded-lg border border-gray-800 bg-gray-900 p-4">
          <h2 className="mb-2 font-semibold">Authentication</h2>
          <dl className="space-y-1 text-sm">
            <div className="flex justify-between gap-4">
              <dt className="text-gray-500">Signed in as</dt>
              <dd>{username ?? '—'}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-gray-500">Session token</dt>
              <dd>Stored in localStorage</dd>
            </div>
          </dl>
          <button
            onClick={handleLogout}
            className="mt-4 rounded bg-red-800 px-3 py-1.5 text-sm text-white hover:bg-red-700"
          >
            Logout
          </button>
        </section>

        <section className="rounded-lg border border-gray-800 bg-gray-900 p-4">
          <h2 className="mb-2 font-semibold">About</h2>
          <p className="text-sm text-gray-400">
            Muse AI Orchestrator — frontend v0.1.0. No secrets are stored in this
            frontend; the API base URL is configured through the VITE_API_URL
            environment variable at build time.
          </p>
        </section>
      </div>
    </div>
  )
}
