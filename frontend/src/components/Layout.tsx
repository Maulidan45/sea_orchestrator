import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'

const NAV = [
  { to: '/', label: 'Overview', end: true },
  { to: '/chat', label: 'AI Chat' },
  { to: '/images', label: 'Image Generation' },
  { to: '/workers', label: 'Workers' },
  { to: '/tasks', label: 'Task Manager' },
  { to: '/models', label: 'Model Manager' },
  { to: '/logs', label: 'Logs' },
  { to: '/settings', label: 'Settings' },
]

export default function Layout() {
  const { username, logout } = useAuth()
  const navigate = useNavigate()

  function handleLogout() {
    logout()
    navigate('/login')
  }

  return (
    <div className="flex min-h-screen">
      <aside className="w-56 shrink-0 border-r border-gray-800 bg-gray-900 p-4 max-md:hidden">
        <h1 className="mb-1 text-lg font-bold">Muse AI</h1>
        <p className="mb-6 text-xs text-gray-500">Orchestrator</p>
        <nav className="space-y-1">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `block rounded px-3 py-2 text-sm ${
                  isActive ? 'bg-sky-600 text-white' : 'text-gray-300 hover:bg-gray-800'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-8 border-t border-gray-800 pt-4 text-xs text-gray-400">
          <p>Signed in as</p>
          <p className="truncate font-medium text-gray-200">{username ?? '—'}</p>
          <button
            onClick={handleLogout}
            className="mt-3 rounded bg-gray-800 px-3 py-1.5 text-gray-200 hover:bg-gray-700"
          >
            Logout
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="border-b border-gray-800 bg-gray-900 px-4 py-3 md:hidden">
          <div className="mb-2 flex items-center justify-between">
            <span className="font-bold">Muse AI Orchestrator</span>
            <button
              onClick={handleLogout}
              className="rounded bg-gray-800 px-2 py-1 text-xs text-gray-200"
            >
              Logout
            </button>
          </div>
          <nav className="flex flex-wrap gap-1">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `rounded px-2 py-1 text-xs ${
                    isActive ? 'bg-sky-600 text-white' : 'bg-gray-800 text-gray-300'
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </header>
        <main className="flex-1 p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
