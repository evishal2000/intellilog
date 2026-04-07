import React, { useState, useEffect } from 'react'
import {
  Bell,
  Mail,
  CheckCircle,
  XCircle,
  Clock,
  RefreshCw,
  Send
} from 'lucide-react'
import { format, parseISO, formatDistanceToNow } from 'date-fns'
import { clsx } from 'clsx'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer
} from 'recharts'

const API_URL = import.meta.env.VITE_API_URL || ''

const statusConfig = {
  sent: { 
    icon: CheckCircle, 
    color: 'text-green-400', 
    bg: 'bg-green-500/10 border-green-500/30',
    label: 'Sent'
  },
  pending: { 
    icon: Clock, 
    color: 'text-yellow-400', 
    bg: 'bg-yellow-500/10 border-yellow-500/30',
    label: 'Pending'
  },
  failed: { 
    icon: XCircle, 
    color: 'text-red-400', 
    bg: 'bg-red-500/10 border-red-500/30',
    label: 'Failed'
  },
  suppressed: {
    icon: Clock,
    color: 'text-gray-400',
    bg: 'bg-gray-500/10 border-gray-500/30',
    label: 'Suppressed'
  }
}

function AlertRow({ alert, onRetry }) {
  const status = statusConfig[alert.status] || statusConfig.pending
  const StatusIcon = status.icon
  const [retrying, setRetrying] = useState(false)

  const handleRetry = async () => {
    setRetrying(true)
    try {
      await onRetry(alert.id)
    } finally {
      setRetrying(false)
    }
  }

  return (
    <div className="p-4 border-b border-[var(--border-color)] hover:bg-[var(--bg-elevated)] transition-colors">
      <div className="flex items-start gap-4">
        {/* Status Icon */}
        <div className={clsx('p-2 rounded-lg', status.bg)}>
          <StatusIcon className={clsx('w-5 h-5', status.color)} />
        </div>

        {/* Content */}
        <div className="flex-1 min-w-0">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h4 className="font-medium truncate">{alert.subject}</h4>
              <div className="flex items-center gap-3 mt-1 text-sm text-[var(--text-muted)]">
                <span className="flex items-center gap-1">
                  <Mail className="w-3 h-3" />
                  {alert.recipient}
                </span>
                <span>•</span>
                <span>{alert.service_name}</span>
                <span>•</span>
                <span>
                  {formatDistanceToNow(parseISO(alert.timestamp), { addSuffix: true })}
                </span>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <span className={clsx(
                'px-2 py-1 rounded text-xs font-medium border',
                status.bg, status.color
              )}>
                {status.label}
              </span>
              {alert.status === 'failed' && (
                <button
                  onClick={handleRetry}
                  disabled={retrying}
                  className="flex items-center gap-1 px-2 py-1 text-xs bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded hover:bg-[var(--bg-card)] transition-colors disabled:opacity-50"
                >
                  <RefreshCw className={clsx('w-3 h-3', retrying && 'animate-spin')} />
                  Retry
                </button>
              )}
            </div>
          </div>
          
          {alert.error_message && (
            <p className="mt-2 text-sm text-red-400 bg-red-500/10 p-2 rounded">
              {alert.error_message}
            </p>
          )}
        </div>
      </div>
    </div>
  )
}

function Alerts() {
  const [alerts, setAlerts] = useState([])
  const [stats, setStats] = useState(null)
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState({ status: '' })

  const fetchData = async () => {
    try {
      const params = new URLSearchParams()
      if (filter.status) params.append('status', filter.status)
      params.append('limit', '100')

      const [alertsRes, statsRes] = await Promise.all([
        fetch(`${API_URL}/api/alerts/?${params}`),
        fetch(`${API_URL}/api/alerts/stats?hours=24`)
      ])

      if (alertsRes.ok) setAlerts(await alertsRes.json())
      if (statsRes.ok) setStats(await statsRes.json())
    } catch (error) {
      console.error('Failed to fetch alerts:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchData()
    const interval = setInterval(fetchData, 30000)
    return () => clearInterval(interval)
  }, [filter])

  const handleRetry = async (alertId) => {
    try {
      const res = await fetch(`${API_URL}/api/alerts/${alertId}/retry`, {
        method: 'POST'
      })
      if (res.ok) {
        fetchData()
      }
    } catch (error) {
      console.error('Failed to retry alert:', error)
    }
  }

  const chartData = stats?.hourly_trend?.map(d => ({
    time: format(parseISO(d.timestamp), 'HH:mm'),
    count: d.count
  })) || []

  return (
    <div className="p-8">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold">Alert History</h1>
          <p className="text-[var(--text-secondary)]">
            Track notification delivery status
          </p>
        </div>
        <button
          onClick={fetchData}
          disabled={loading}
          className="flex items-center gap-2 px-4 py-2 bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded-lg hover:bg-[var(--bg-card)] transition-colors"
        >
          <RefreshCw className={clsx('w-4 h-4', loading && 'animate-spin')} />
          Refresh
        </button>
      </div>

      {/* Stats Cards */}
      {stats && (
        <div className="grid grid-cols-4 gap-4 mb-6">
          <div className="bg-[var(--bg-card)] rounded-lg border border-[var(--border-color)] p-4">
            <div className="flex items-center gap-2 text-[var(--text-muted)] mb-2">
              <Bell className="w-4 h-4" />
              <span className="text-sm">Total (24h)</span>
            </div>
            <p className="text-3xl font-bold">{stats.total}</p>
          </div>
          <div className="bg-green-500/10 border border-green-500/30 rounded-lg p-4">
            <div className="flex items-center gap-2 text-green-400 mb-2">
              <CheckCircle className="w-4 h-4" />
              <span className="text-sm">Sent</span>
            </div>
            <p className="text-3xl font-bold text-green-400">{stats.by_status?.sent || 0}</p>
          </div>
          <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-4">
            <div className="flex items-center gap-2 text-yellow-400 mb-2">
              <Clock className="w-4 h-4" />
              <span className="text-sm">Pending</span>
            </div>
            <p className="text-3xl font-bold text-yellow-400">{stats.by_status?.pending || 0}</p>
          </div>
          <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-4">
            <div className="flex items-center gap-2 text-red-400 mb-2">
              <XCircle className="w-4 h-4" />
              <span className="text-sm">Failed</span>
            </div>
            <p className="text-3xl font-bold text-red-400">{stats.by_status?.failed || 0}</p>
          </div>
        </div>
      )}

      {/* Chart */}
      {chartData.length > 0 && (
        <div className="bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)] p-6 mb-6">
          <h3 className="font-semibold mb-4">Alert Volume (24h)</h3>
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <XAxis dataKey="time" stroke="#606070" fontSize={12} />
                <YAxis stroke="#606070" fontSize={12} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#1a1a24',
                    border: '1px solid #2a2a3a',
                    borderRadius: '8px'
                  }}
                />
                <Bar dataKey="count" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="flex items-center gap-4 mb-6">
        <select
          value={filter.status}
          onChange={(e) => setFilter({ status: e.target.value })}
          className="px-3 py-2 bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded-lg text-[var(--text-primary)]"
        >
          <option value="">All Statuses</option>
          <option value="sent">Sent</option>
          <option value="pending">Pending</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      {/* Alert List */}
      <div className="bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)] overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center h-64">
            <RefreshCw className="w-8 h-8 text-[var(--text-muted)] animate-spin" />
          </div>
        ) : alerts.length === 0 ? (
          <div className="text-center py-16">
            <Bell className="w-12 h-12 text-[var(--text-muted)] mx-auto mb-4 opacity-50" />
            <p className="text-[var(--text-muted)]">No alerts found</p>
          </div>
        ) : (
          <div>
            {alerts.map(alert => (
              <AlertRow
                key={alert.id}
                alert={alert}
                onRetry={handleRetry}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

export default Alerts
