import React, { useState, useEffect } from 'react'
import {
  AlertTriangle,
  CheckCircle,
  Clock,
  Filter,
  RefreshCw,
  ChevronDown,
  ChevronRight,
  Eye,
  X
} from 'lucide-react'
import { format, parseISO, formatDistanceToNow } from 'date-fns'
import { clsx } from 'clsx'
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer
} from 'recharts'

const API_URL = import.meta.env.VITE_API_URL || ''

const severityConfig = {
  critical: { color: 'red', icon: '🔴', bg: 'bg-red-500/10 border-red-500/30 text-red-400' },
  high: { color: 'orange', icon: '🟠', bg: 'bg-orange-500/10 border-orange-500/30 text-orange-400' },
  medium: { color: 'yellow', icon: '🟡', bg: 'bg-yellow-500/10 border-yellow-500/30 text-yellow-400' },
  low: { color: 'blue', icon: '🔵', bg: 'bg-blue-500/10 border-blue-500/30 text-blue-400' }
}

const statusConfig = {
  open: { label: 'Open', color: 'text-red-400', bg: 'bg-red-500/10' },
  acknowledged: { label: 'Acknowledged', color: 'text-yellow-400', bg: 'bg-yellow-500/10' },
  resolved: { label: 'Resolved', color: 'text-green-400', bg: 'bg-green-500/10' },
  false_positive: { label: 'False Positive', color: 'text-gray-400', bg: 'bg-gray-500/10' }
}

function AnomalyCard({ anomaly, onUpdate, onViewDetails }) {
  const [updating, setUpdating] = useState(false)

  const handleStatusChange = async (newStatus) => {
    setUpdating(true)
    try {
      const res = await fetch(`${API_URL}/api/anomalies/${anomaly.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: newStatus })
      })
      if (res.ok) {
        onUpdate()
      }
    } catch (error) {
      console.error('Failed to update anomaly:', error)
    } finally {
      setUpdating(false)
    }
  }

  const severity = severityConfig[anomaly.severity] || severityConfig.low
  const status = statusConfig[anomaly.status] || statusConfig.open

  return (
    <div className={clsx(
      'bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)] overflow-hidden card-hover',
      anomaly.status === 'open' && anomaly.severity === 'critical' && 'glow-red'
    )}>
      {/* Header */}
      <div className="p-4 border-b border-[var(--border-color)]">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-3">
            <span className={clsx('px-2 py-1 rounded border text-xs font-semibold', severity.bg)}>
              {anomaly.severity.toUpperCase()}
            </span>
            <div>
              <h3 className="font-semibold">{anomaly.service_name}</h3>
              <p className="text-xs text-[var(--text-muted)]">
                {formatDistanceToNow(parseISO(anomaly.timestamp), { addSuffix: true })}
              </p>
            </div>
          </div>
          <div className={clsx('px-2 py-1 rounded text-xs', status.bg, status.color)}>
            {status.label}
          </div>
        </div>
      </div>

      {/* Body */}
      <div className="p-4">
        {/* Score */}
        <div className="mb-4">
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm text-[var(--text-muted)]">Anomaly Score</span>
            <span className="text-lg font-semibold">
              {(anomaly.anomaly_score * 100).toFixed(1)}%
            </span>
          </div>
          <div className="h-2 bg-[var(--bg-elevated)] rounded-full overflow-hidden">
            <div 
              className={clsx(
                'h-full rounded-full transition-all',
                anomaly.anomaly_score >= 0.9 ? 'bg-red-500' :
                anomaly.anomaly_score >= 0.8 ? 'bg-orange-500' :
                anomaly.anomaly_score >= 0.7 ? 'bg-yellow-500' : 'bg-blue-500'
              )}
              style={{ width: `${anomaly.anomaly_score * 100}%` }}
            />
          </div>
        </div>

        {/* Root Cause */}
        {anomaly.root_cause_summary && (
          <div className="mb-4">
            <span className="text-xs text-[var(--text-muted)]">Contributing Factors</span>
            <p className="text-sm mt-1">{anomaly.root_cause_summary}</p>
          </div>
        )}

        {/* Features */}
        {anomaly.features && (
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div className="bg-[var(--bg-elevated)] p-2 rounded">
              <span className="text-[var(--text-muted)]">Error Rate</span>
              <p className="font-medium">{((anomaly.features.error_rate || 0) * 100).toFixed(1)}%</p>
            </div>
            <div className="bg-[var(--bg-elevated)] p-2 rounded">
              <span className="text-[var(--text-muted)]">Log Rate</span>
              <p className="font-medium">{(anomaly.features.log_rate || 0).toFixed(1)}/s</p>
            </div>
          </div>
        )}
      </div>

      {/* Actions */}
      <div className="p-4 border-t border-[var(--border-color)] flex items-center justify-between">
        <div className="flex items-center gap-2">
          {anomaly.status === 'open' && (
            <button
              onClick={() => handleStatusChange('acknowledged')}
              disabled={updating}
              className="flex items-center gap-1 px-3 py-1.5 text-xs bg-yellow-500/10 text-yellow-400 rounded-lg hover:bg-yellow-500/20 transition-colors disabled:opacity-50"
            >
              <Eye className="w-3 h-3" />
              Acknowledge
            </button>
          )}
          {(anomaly.status === 'open' || anomaly.status === 'acknowledged') && (
            <button
              onClick={() => handleStatusChange('resolved')}
              disabled={updating}
              className="flex items-center gap-1 px-3 py-1.5 text-xs bg-green-500/10 text-green-400 rounded-lg hover:bg-green-500/20 transition-colors disabled:opacity-50"
            >
              <CheckCircle className="w-3 h-3" />
              Resolve
            </button>
          )}
        </div>
        <button
          onClick={() => onViewDetails(anomaly)}
          className="text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        >
          View Details →
        </button>
      </div>
    </div>
  )
}

function AnomalyDetailModal({ anomaly, onClose }) {
  const [logs, setLogs] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const fetchLogs = async () => {
      try {
        const res = await fetch(`${API_URL}/api/anomalies/${anomaly.id}/logs`)
        if (res.ok) {
          setLogs(await res.json())
        }
      } catch (error) {
        console.error('Failed to fetch anomaly logs:', error)
      } finally {
        setLoading(false)
      }
    }
    fetchLogs()
  }, [anomaly.id])

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-8">
      <div className="bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)] max-w-4xl w-full max-h-[80vh] overflow-hidden flex flex-col">
        {/* Header */}
        <div className="p-6 border-b border-[var(--border-color)] flex items-center justify-between">
          <div>
            <h2 className="text-xl font-bold">Anomaly Details</h2>
            <p className="text-sm text-[var(--text-muted)]">
              {anomaly.service_name} • {format(parseISO(anomaly.timestamp), 'PPpp')}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-lg hover:bg-[var(--bg-elevated)]"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-6">
          <div className="grid grid-cols-2 gap-6 mb-6">
            <div className="bg-[var(--bg-elevated)] p-4 rounded-lg">
              <span className="text-sm text-[var(--text-muted)]">Anomaly Score</span>
              <p className="text-3xl font-bold">{(anomaly.anomaly_score * 100).toFixed(1)}%</p>
            </div>
            <div className="bg-[var(--bg-elevated)] p-4 rounded-lg">
              <span className="text-sm text-[var(--text-muted)]">Severity</span>
              <p className="text-3xl font-bold capitalize">{anomaly.severity}</p>
            </div>
          </div>

          {anomaly.root_cause_summary && (
            <div className="mb-6">
              <h3 className="font-semibold mb-2">Root Cause Summary</h3>
              <p className="bg-[var(--bg-elevated)] p-4 rounded-lg">
                {anomaly.root_cause_summary}
              </p>
            </div>
          )}

          {anomaly.features && (
            <div className="mb-6">
              <h3 className="font-semibold mb-2">Detection Features</h3>
              <div className="grid grid-cols-5 gap-3">
                {Object.entries(anomaly.features).filter(([k]) => k !== 'time_bucket').map(([key, value]) => (
                  <div key={key} className="bg-[var(--bg-elevated)] p-3 rounded-lg">
                    <span className="text-xs text-[var(--text-muted)] capitalize">
                      {key.replace(/_/g, ' ')}
                    </span>
                    <p className="font-semibold">
                      {typeof value === 'number' ? value.toFixed(2) : value}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div>
            <h3 className="font-semibold mb-2">Associated Logs</h3>
            {loading ? (
              <div className="text-center py-8 text-[var(--text-muted)]">Loading logs...</div>
            ) : logs.length === 0 ? (
              <div className="text-center py-8 text-[var(--text-muted)]">No associated logs</div>
            ) : (
              <div className="bg-[var(--bg-elevated)] rounded-lg overflow-hidden max-h-64 overflow-y-auto">
                {logs.map((log, idx) => (
                  <div 
                    key={idx}
                    className="p-3 border-b border-[var(--border-color)] font-mono text-sm"
                  >
                    <span className="text-[var(--text-muted)]">
                      {format(parseISO(log.timestamp), 'HH:mm:ss')}
                    </span>
                    <span className={clsx('mx-2', `log-level-${log.level}`)}>
                      [{log.level}]
                    </span>
                    <span>{log.message}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

function Anomalies() {
  const [anomalies, setAnomalies] = useState([])
  const [stats, setStats] = useState(null)
  const [timeline, setTimeline] = useState([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState({ status: '', severity: '', service: '' })
  const [selectedAnomaly, setSelectedAnomaly] = useState(null)

  const fetchData = async () => {
    try {
      const params = new URLSearchParams()
      if (filter.status) params.append('status', filter.status)
      if (filter.severity) params.append('severity', filter.severity)
      if (filter.service) params.append('service_name', filter.service)

      const [anomaliesRes, statsRes, timelineRes] = await Promise.all([
        fetch(`${API_URL}/api/anomalies/?${params}`),
        fetch(`${API_URL}/api/anomalies/stats?hours=24`),
        fetch(`${API_URL}/api/metrics/anomalies/timeline?interval=1h&hours=24`)
      ])

      if (anomaliesRes.ok) setAnomalies(await anomaliesRes.json())
      if (statsRes.ok) setStats(await statsRes.json())
      if (timelineRes.ok) setTimeline((await timelineRes.json()).data || [])
    } catch (error) {
      console.error('Failed to fetch anomalies:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchData()
    const interval = setInterval(fetchData, 30000)
    return () => clearInterval(interval)
  }, [filter])

  const chartData = timeline.map(d => ({
    ...d,
    time: format(parseISO(d.timestamp), 'HH:mm')
  }))

  return (
    <div className="p-8">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold">Anomaly Detection</h1>
          <p className="text-[var(--text-secondary)]">
            ML-powered anomaly detection across all services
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

      {/* Stats */}
      {stats && (
        <div className="grid grid-cols-5 gap-4 mb-6">
          <div className="bg-[var(--bg-card)] rounded-lg border border-[var(--border-color)] p-4">
            <span className="text-sm text-[var(--text-muted)]">Total (24h)</span>
            <p className="text-2xl font-bold">{stats.total}</p>
          </div>
          <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-4">
            <span className="text-sm text-red-400">Critical</span>
            <p className="text-2xl font-bold text-red-400">{stats.by_severity?.critical || 0}</p>
          </div>
          <div className="bg-orange-500/10 border border-orange-500/30 rounded-lg p-4">
            <span className="text-sm text-orange-400">High</span>
            <p className="text-2xl font-bold text-orange-400">{stats.by_severity?.high || 0}</p>
          </div>
          <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-4">
            <span className="text-sm text-yellow-400">Medium</span>
            <p className="text-2xl font-bold text-yellow-400">{stats.by_severity?.medium || 0}</p>
          </div>
          <div className="bg-blue-500/10 border border-blue-500/30 rounded-lg p-4">
            <span className="text-sm text-blue-400">Low</span>
            <p className="text-2xl font-bold text-blue-400">{stats.by_severity?.low || 0}</p>
          </div>
        </div>
      )}

      {/* Timeline Chart */}
      <div className="bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)] p-6 mb-6">
        <h3 className="font-semibold mb-4">Anomaly Timeline (24h)</h3>
        <div className="h-48">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData}>
              <XAxis dataKey="time" stroke="#606070" fontSize={12} />
              <YAxis stroke="#606070" fontSize={12} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#1a1a24',
                  border: '1px solid #2a2a3a',
                  borderRadius: '8px'
                }}
              />
              <Area type="monotone" dataKey="total" stroke="#ef4444" fill="#ef4444" fillOpacity={0.2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-4 mb-6">
        <select
          value={filter.status}
          onChange={(e) => setFilter(prev => ({ ...prev, status: e.target.value }))}
          className="px-3 py-2 bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded-lg text-[var(--text-primary)]"
        >
          <option value="">All Statuses</option>
          <option value="open">Open</option>
          <option value="acknowledged">Acknowledged</option>
          <option value="resolved">Resolved</option>
        </select>
        <select
          value={filter.severity}
          onChange={(e) => setFilter(prev => ({ ...prev, severity: e.target.value }))}
          className="px-3 py-2 bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded-lg text-[var(--text-primary)]"
        >
          <option value="">All Severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
      </div>

      {/* Anomaly Grid */}
      {loading ? (
        <div className="flex items-center justify-center h-64">
          <RefreshCw className="w-8 h-8 text-[var(--text-muted)] animate-spin" />
        </div>
      ) : anomalies.length === 0 ? (
        <div className="text-center py-16 bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)]">
          <AlertTriangle className="w-12 h-12 text-[var(--text-muted)] mx-auto mb-4 opacity-50" />
          <p className="text-[var(--text-muted)]">No anomalies detected</p>
        </div>
      ) : (
        <div className="grid grid-cols-3 gap-6">
          {anomalies.map(anomaly => (
            <AnomalyCard
              key={anomaly.id}
              anomaly={anomaly}
              onUpdate={fetchData}
              onViewDetails={setSelectedAnomaly}
            />
          ))}
        </div>
      )}

      {/* Detail Modal */}
      {selectedAnomaly && (
        <AnomalyDetailModal
          anomaly={selectedAnomaly}
          onClose={() => setSelectedAnomaly(null)}
        />
      )}
    </div>
  )
}

export default Anomalies
