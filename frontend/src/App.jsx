import React, { useState, useEffect } from 'react'
import { Routes, Route, NavLink, useLocation } from 'react-router-dom'
import { 
  Activity, 
  AlertTriangle, 
  Bell, 
  BarChart3, 
  Server, 
  FileText,
  Settings,
  Zap
} from 'lucide-react'
import Dashboard from './pages/Dashboard'
import Logs from './pages/Logs'
import Anomalies from './pages/Anomalies'
import Alerts from './pages/Alerts'
import Services from './pages/Services'
import { clsx } from 'clsx'

const API_URL = import.meta.env.VITE_API_URL || ''

function App() {
  const [systemMetrics, setSystemMetrics] = useState(null)
  const location = useLocation()

  useEffect(() => {
    const fetchMetrics = async () => {
      try {
        const res = await fetch(`${API_URL}/api/metrics/`)
        if (res.ok) {
          const data = await res.json()
          setSystemMetrics(data)
        }
      } catch (error) {
        console.error('Failed to fetch metrics:', error)
      }
    }

    fetchMetrics()
    const interval = setInterval(fetchMetrics, 10000)
    return () => clearInterval(interval)
  }, [])

  const navItems = [
    { path: '/', icon: BarChart3, label: 'Dashboard' },
    { path: '/logs', icon: FileText, label: 'Logs' },
    { path: '/anomalies', icon: AlertTriangle, label: 'Anomalies' },
    { path: '/alerts', icon: Bell, label: 'Alerts' },
    { path: '/services', icon: Server, label: 'Services' },
  ]

  return (
    <div className="min-h-screen bg-[var(--bg-primary)] grid-pattern">
      {/* Sidebar */}
      <aside className="fixed left-0 top-0 h-full w-64 bg-[var(--bg-secondary)] border-r border-[var(--border-color)] flex flex-col z-50">
        {/* Logo */}
        <div className="p-6 border-b border-[var(--border-color)]">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-green-500 to-blue-500 flex items-center justify-center">
              <Zap className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="font-bold text-lg gradient-text">IntelliLog</h1>
              <p className="text-xs text-[var(--text-muted)]">Log Intelligence</p>
            </div>
          </div>
        </div>

        {/* Navigation */}
        <nav className="flex-1 p-4">
          <ul className="space-y-1">
            {navItems.map(({ path, icon: Icon, label }) => (
              <li key={path}>
                <NavLink
                  to={path}
                  className={({ isActive }) => clsx(
                    'flex items-center gap-3 px-4 py-3 rounded-lg transition-all',
                    isActive 
                      ? 'bg-[var(--accent-green)]/10 text-[var(--accent-green)] border border-[var(--accent-green)]/20' 
                      : 'text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]'
                  )}
                >
                  <Icon className="w-5 h-5" />
                  <span className="font-medium">{label}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        {/* Status Footer */}
        <div className="p-4 border-t border-[var(--border-color)]">
          <div className="bg-[var(--bg-elevated)] rounded-lg p-4">
            <div className="flex items-center gap-2 mb-3">
              <Activity className="w-4 h-4 text-[var(--accent-green)]" />
              <span className="text-sm font-medium">System Status</span>
            </div>
            {systemMetrics ? (
              <div className="space-y-2 text-xs">
                <div className="flex justify-between">
                  <span className="text-[var(--text-muted)]">Services</span>
                  <span>{systemMetrics.total_services}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--text-muted)]">Logs/sec</span>
                  <span className="text-[var(--accent-green)]">
                    {systemMetrics.log_rate_per_second?.toFixed(1)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--text-muted)]">Active Anomalies</span>
                  <span className={systemMetrics.active_anomalies > 0 ? 'text-[var(--accent-red)]' : ''}>
                    {systemMetrics.active_anomalies}
                  </span>
                </div>
              </div>
            ) : (
              <div className="text-xs text-[var(--text-muted)]">Loading...</div>
            )}
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="ml-64 min-h-screen">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/logs" element={<Logs />} />
          <Route path="/anomalies" element={<Anomalies />} />
          <Route path="/alerts" element={<Alerts />} />
          <Route path="/services" element={<Services />} />
        </Routes>
      </main>
    </div>
  )
}

export default App
