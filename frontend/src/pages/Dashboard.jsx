import React, { useState, useEffect } from 'react'
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell
} from 'recharts'
import { 
  Activity, 
  AlertTriangle, 
  FileText, 
  Bell,
  TrendingUp,
  TrendingDown,
  Clock,
  Server
} from 'lucide-react'
import { format, parseISO } from 'date-fns'

const API_URL = import.meta.env.VITE_API_URL || ''

const COLORS = {
  DEBUG: '#6b7280',
  INFO: '#3b82f6',
  WARNING: '#eab308',
  ERROR: '#f97316',
  CRITICAL: '#ef4444'
}

const SEVERITY_COLORS = {
  low: '#3b82f6',
  medium: '#eab308',
  high: '#f97316',
  critical: '#ef4444'
}

function StatCard({ title, value, subtitle, icon: Icon, trend, color = 'green' }) {
  const colorClasses = {
    green: 'from-green-500/20 to-green-500/5 border-green-500/30',
    blue: 'from-blue-500/20 to-blue-500/5 border-blue-500/30',
    yellow: 'from-yellow-500/20 to-yellow-500/5 border-yellow-500/30',
    red: 'from-red-500/20 to-red-500/5 border-red-500/30',
  }

  const iconColors = {
    green: 'text-green-400',
    blue: 'text-blue-400',
    yellow: 'text-yellow-400',
    red: 'text-red-400',
  }

  return (
    <div className={`bg-gradient-to-br ${colorClasses[color]} rounded-xl border p-6 card-hover`}>
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm text-[var(--text-muted)] mb-1">{title}</p>
          <p className="text-3xl font-bold">{value}</p>
          {subtitle && (
            <p className="text-sm text-[var(--text-secondary)] mt-1">{subtitle}</p>
          )}
        </div>
        <div className={`p-3 rounded-lg bg-black/20 ${iconColors[color]}`}>
          <Icon className="w-6 h-6" />
        </div>
      </div>
      {trend !== undefined && (
        <div className="mt-4 flex items-center gap-2">
          {trend >= 0 ? (
            <TrendingUp className="w-4 h-4 text-green-400" />
          ) : (
            <TrendingDown className="w-4 h-4 text-red-400" />
          )}
          <span className={`text-sm ${trend >= 0 ? 'text-green-400' : 'text-red-400'}`}>
            {Math.abs(trend)}% from last hour
          </span>
        </div>
      )}
    </div>
  )
}

function ServiceHealthCard({ service }) {
  const statusColors = {
    healthy: 'bg-green-500',
    warning: 'bg-yellow-500',
    critical: 'bg-red-500',
    unknown: 'bg-gray-500'
  }

  return (
    <div className="flex items-center justify-between p-4 bg-[var(--bg-elevated)] rounded-lg border border-[var(--border-color)]">
      <div className="flex items-center gap-3">
        <div className={`w-2 h-2 rounded-full ${statusColors[service.status]} ${service.status === 'critical' ? 'animate-pulse' : ''}`} />
        <div>
          <p className="font-medium">{service.service_name}</p>
          <p className="text-xs text-[var(--text-muted)]">
            {service.log_count} logs/hr • {service.error_rate}% errors
          </p>
        </div>
      </div>
      {service.anomaly_count > 0 && (
        <div className="flex items-center gap-1 text-red-400 text-sm">
          <AlertTriangle className="w-4 h-4" />
          <span>{service.anomaly_count}</span>
        </div>
      )}
    </div>
  )
}

function Dashboard() {
  const [metrics, setMetrics] = useState(null)
  const [logVolume, setLogVolume] = useState([])
  const [serviceHealth, setServiceHealth] = useState([])
  const [recentAnomalies, setRecentAnomalies] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [metricsRes, volumeRes, healthRes, anomaliesRes] = await Promise.all([
          fetch(`${API_URL}/api/metrics/`),
          fetch(`${API_URL}/api/metrics/logs/volume?interval=5m&hours=6`),
          fetch(`${API_URL}/api/metrics/health`),
          fetch(`${API_URL}/api/anomalies/active`)
        ])

        if (metricsRes.ok) setMetrics(await metricsRes.json())
        if (volumeRes.ok) setLogVolume((await volumeRes.json()).data || [])
        if (healthRes.ok) setServiceHealth((await healthRes.json()).services || [])
        if (anomaliesRes.ok) setRecentAnomalies(await anomaliesRes.json())
      } catch (error) {
        console.error('Failed to fetch dashboard data:', error)
      } finally {
        setLoading(false)
      }
    }

    fetchData()
    const interval = setInterval(fetchData, 15000)
    return () => clearInterval(interval)
  }, [])

  const formatTime = (timestamp) => {
    try {
      return format(parseISO(timestamp), 'HH:mm')
    } catch {
      return timestamp
    }
  }

  const chartData = logVolume.map(d => ({
    ...d,
    time: formatTime(d.timestamp)
  }))

  if (loading) {
    return (
      <div className="p-8 flex items-center justify-center min-h-screen">
        <div className="text-center">
          <Activity className="w-12 h-12 text-green-500 animate-pulse mx-auto mb-4" />
          <p className="text-[var(--text-secondary)]">Loading dashboard...</p>
        </div>
      </div>
    )
  }

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-2xl font-bold mb-2">Dashboard</h1>
        <p className="text-[var(--text-secondary)]">
          Real-time overview of your log intelligence platform
        </p>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-4 gap-6 mb-8">
        <StatCard
          title="Total Logs (24h)"
          value={metrics?.total_logs_24h?.toLocaleString() || '0'}
          subtitle={`${metrics?.log_rate_per_second?.toFixed(1) || 0} logs/sec`}
          icon={FileText}
          color="blue"
        />
        <StatCard
          title="Active Anomalies"
          value={metrics?.active_anomalies || 0}
          subtitle={`${metrics?.total_anomalies_24h || 0} detected today`}
          icon={AlertTriangle}
          color={metrics?.active_anomalies > 0 ? 'red' : 'green'}
        />
        <StatCard
          title="Alerts Sent (24h)"
          value={metrics?.total_alerts_24h || 0}
          icon={Bell}
          color="yellow"
        />
        <StatCard
          title="Services"
          value={metrics?.total_services || 0}
          subtitle={`${metrics?.services_with_anomalies?.length || 0} with issues`}
          icon={Server}
          color="green"
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-3 gap-6 mb-8">
        {/* Log Volume Chart */}
        <div className="col-span-2 bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)] p-6">
          <h3 className="font-semibold mb-4 flex items-center gap-2">
            <Activity className="w-5 h-5 text-green-400" />
            Log Volume (Last 6 Hours)
          </h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id="colorTotal" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#22c55e" stopOpacity={0.3}/>
                    <stop offset="95%" stopColor="#22c55e" stopOpacity={0}/>
                  </linearGradient>
                  <linearGradient id="colorError" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3}/>
                    <stop offset="95%" stopColor="#ef4444" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#2a2a3a" />
                <XAxis 
                  dataKey="time" 
                  stroke="#606070"
                  fontSize={12}
                />
                <YAxis 
                  stroke="#606070"
                  fontSize={12}
                />
                <Tooltip 
                  contentStyle={{
                    backgroundColor: '#1a1a24',
                    border: '1px solid #2a2a3a',
                    borderRadius: '8px'
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="total"
                  stroke="#22c55e"
                  fillOpacity={1}
                  fill="url(#colorTotal)"
                  name="Total"
                />
                <Area
                  type="monotone"
                  dataKey="ERROR"
                  stroke="#ef4444"
                  fillOpacity={1}
                  fill="url(#colorError)"
                  name="Errors"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Log Level Distribution */}
        <div className="bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)] p-6">
          <h3 className="font-semibold mb-4">Log Level Distribution</h3>
          <div className="h-64 flex items-center justify-center">
            {chartData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={[
                      { name: 'DEBUG', value: chartData.reduce((sum, d) => sum + (d.DEBUG || 0), 0) },
                      { name: 'INFO', value: chartData.reduce((sum, d) => sum + (d.INFO || 0), 0) },
                      { name: 'WARNING', value: chartData.reduce((sum, d) => sum + (d.WARNING || 0), 0) },
                      { name: 'ERROR', value: chartData.reduce((sum, d) => sum + (d.ERROR || 0), 0) },
                      { name: 'CRITICAL', value: chartData.reduce((sum, d) => sum + (d.CRITICAL || 0), 0) },
                    ].filter(d => d.value > 0)}
                    cx="50%"
                    cy="50%"
                    innerRadius={50}
                    outerRadius={80}
                    paddingAngle={2}
                    dataKey="value"
                  >
                    {Object.entries(COLORS).map(([name, color]) => (
                      <Cell key={name} fill={color} />
                    ))}
                  </Pie>
                  <Tooltip 
                    contentStyle={{
                      backgroundColor: '#1a1a24',
                      border: '1px solid #2a2a3a',
                      borderRadius: '8px'
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <p className="text-[var(--text-muted)]">No data available</p>
            )}
          </div>
          <div className="flex flex-wrap gap-3 justify-center mt-4">
            {Object.entries(COLORS).map(([level, color]) => (
              <div key={level} className="flex items-center gap-2 text-xs">
                <div className="w-3 h-3 rounded" style={{ backgroundColor: color }} />
                <span className="text-[var(--text-secondary)]">{level}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Bottom Row */}
      <div className="grid grid-cols-2 gap-6">
        {/* Service Health */}
        <div className="bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)] p-6">
          <h3 className="font-semibold mb-4 flex items-center gap-2">
            <Server className="w-5 h-5 text-blue-400" />
            Service Health
          </h3>
          <div className="space-y-3 max-h-80 overflow-y-auto">
            {serviceHealth.length > 0 ? (
              serviceHealth.map((service, idx) => (
                <ServiceHealthCard key={idx} service={service} />
              ))
            ) : (
              <p className="text-[var(--text-muted)] text-center py-8">
                No services registered
              </p>
            )}
          </div>
        </div>

        {/* Recent Anomalies */}
        <div className="bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)] p-6">
          <h3 className="font-semibold mb-4 flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-red-400" />
            Active Anomalies
          </h3>
          <div className="space-y-3 max-h-80 overflow-y-auto">
            {recentAnomalies.length > 0 ? (
              recentAnomalies.slice(0, 5).map((anomaly) => (
                <div 
                  key={anomaly.id}
                  className="p-4 bg-[var(--bg-elevated)] rounded-lg border border-[var(--border-color)]"
                >
                  <div className="flex items-start justify-between mb-2">
                    <div className="flex items-center gap-2">
                      <span className={`px-2 py-0.5 rounded text-xs font-medium border severity-${anomaly.severity}`}>
                        {anomaly.severity.toUpperCase()}
                      </span>
                      <span className="font-medium">{anomaly.service_name}</span>
                    </div>
                    <span className="text-xs text-[var(--text-muted)]">
                      {format(parseISO(anomaly.timestamp), 'HH:mm')}
                    </span>
                  </div>
                  <p className="text-sm text-[var(--text-secondary)]">
                    Score: {(anomaly.anomaly_score * 100).toFixed(1)}%
                  </p>
                  {anomaly.root_cause_summary && (
                    <p className="text-xs text-[var(--text-muted)] mt-1 line-clamp-2">
                      {anomaly.root_cause_summary}
                    </p>
                  )}
                </div>
              ))
            ) : (
              <div className="text-center py-8">
                <div className="w-12 h-12 rounded-full bg-green-500/20 flex items-center justify-center mx-auto mb-3">
                  <Activity className="w-6 h-6 text-green-400" />
                </div>
                <p className="text-[var(--text-muted)]">All systems normal</p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

export default Dashboard
