import React, { useState, useEffect, useRef } from 'react'
import { 
  Search, 
  Filter, 
  RefreshCw, 
  Download,
  ChevronDown,
  X,
  Play,
  Pause
} from 'lucide-react'
import { format, parseISO } from 'date-fns'
import { clsx } from 'clsx'

const API_URL = import.meta.env.VITE_API_URL || ''

const LOG_LEVELS = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']

const levelColors = {
  DEBUG: 'text-gray-400',
  INFO: 'text-blue-400',
  WARNING: 'text-yellow-400',
  ERROR: 'text-orange-400',
  CRITICAL: 'text-red-400 font-semibold'
}

const levelBgColors = {
  DEBUG: 'bg-gray-500/10 border-gray-500/20',
  INFO: 'bg-blue-500/10 border-blue-500/20',
  WARNING: 'bg-yellow-500/10 border-yellow-500/20',
  ERROR: 'bg-orange-500/10 border-orange-500/20',
  CRITICAL: 'bg-red-500/10 border-red-500/20'
}

function LogEntry({ log, isNew }) {
  const [expanded, setExpanded] = useState(false)

  return (
    <div 
      className={clsx(
        'border-b border-[var(--border-color)] transition-all',
        isNew && 'animate-slide-in bg-green-500/5',
        'hover:bg-[var(--bg-elevated)]'
      )}
    >
      <div 
        className="p-3 cursor-pointer flex items-start gap-4"
        onClick={() => setExpanded(!expanded)}
      >
        {/* Timestamp */}
        <span className="text-xs text-[var(--text-muted)] font-mono whitespace-nowrap">
          {format(parseISO(log.timestamp), 'HH:mm:ss.SSS')}
        </span>
        
        {/* Level */}
        <span className={clsx(
          'text-xs font-medium px-2 py-0.5 rounded border',
          levelBgColors[log.level],
          levelColors[log.level]
        )}>
          {log.level}
        </span>
        
        {/* Service */}
        <span className="text-xs text-[var(--text-secondary)] bg-[var(--bg-elevated)] px-2 py-0.5 rounded whitespace-nowrap">
          {log.service_name}
        </span>
        
        {/* Message */}
        <span className="flex-1 text-sm font-mono-logs truncate">
          {log.message}
        </span>
        
        {/* Expand indicator */}
        <ChevronDown 
          className={clsx(
            'w-4 h-4 text-[var(--text-muted)] transition-transform',
            expanded && 'rotate-180'
          )}
        />
      </div>
      
      {/* Expanded details */}
      {expanded && (
        <div className="px-4 pb-4 pt-2 bg-[var(--bg-secondary)] border-t border-[var(--border-color)]">
          <div className="grid grid-cols-2 gap-4 text-sm">
            <div>
              <span className="text-[var(--text-muted)]">Log ID:</span>
              <span className="ml-2 font-mono">{log.id}</span>
            </div>
            <div>
              <span className="text-[var(--text-muted)]">Timestamp:</span>
              <span className="ml-2 font-mono">
                {format(parseISO(log.timestamp), 'yyyy-MM-dd HH:mm:ss.SSS')}
              </span>
            </div>
            {log.trace_id && (
              <div>
                <span className="text-[var(--text-muted)]">Trace ID:</span>
                <span className="ml-2 font-mono text-blue-400">{log.trace_id}</span>
              </div>
            )}
            {log.span_id && (
              <div>
                <span className="text-[var(--text-muted)]">Span ID:</span>
                <span className="ml-2 font-mono">{log.span_id}</span>
              </div>
            )}
          </div>
          
          <div className="mt-4">
            <span className="text-[var(--text-muted)] text-sm">Full Message:</span>
            <pre className="mt-2 p-3 bg-[var(--bg-primary)] rounded-lg text-sm font-mono-logs whitespace-pre-wrap overflow-x-auto">
              {log.message}
            </pre>
          </div>
          
          {log.metadata && Object.keys(log.metadata).length > 0 && (
            <div className="mt-4">
              <span className="text-[var(--text-muted)] text-sm">Metadata:</span>
              <pre className="mt-2 p-3 bg-[var(--bg-primary)] rounded-lg text-sm font-mono-logs overflow-x-auto">
                {JSON.stringify(log.metadata, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function Logs() {
  const [logs, setLogs] = useState([])
  const [loading, setLoading] = useState(true)
  const [streaming, setStreaming] = useState(false)
  const [filters, setFilters] = useState({
    service_name: '',
    level: '',
    search: ''
  })
  const [services, setServices] = useState([])
  const [showFilters, setShowFilters] = useState(false)
  const [newLogIds, setNewLogIds] = useState(new Set())
  const eventSourceRef = useRef(null)

  // Fetch services for filter dropdown
  useEffect(() => {
    const fetchServices = async () => {
      try {
        const res = await fetch(`${API_URL}/api/services/`)
        if (res.ok) {
          const data = await res.json()
          setServices(data)
        }
      } catch (error) {
        console.error('Failed to fetch services:', error)
      }
    }
    fetchServices()
  }, [])

  // Fetch logs
  const fetchLogs = async () => {
    try {
      setLoading(true)
      const params = new URLSearchParams()
      if (filters.service_name) params.append('service_name', filters.service_name)
      if (filters.level) params.append('level', filters.level)
      if (filters.search) params.append('search', filters.search)
      params.append('limit', '200')

      const res = await fetch(`${API_URL}/api/logs/?${params}`)
      if (res.ok) {
        const data = await res.json()
        setLogs(data)
      }
    } catch (error) {
      console.error('Failed to fetch logs:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchLogs()
  }, [filters])

  // SSE streaming
  const toggleStreaming = () => {
    if (streaming) {
      if (eventSourceRef.current) {
        eventSourceRef.current.close()
        eventSourceRef.current = null
      }
      setStreaming(false)
    } else {
      const params = new URLSearchParams()
      if (filters.service_name) params.append('service_name', filters.service_name)
      if (filters.level) params.append('level', filters.level)

      const eventSource = new EventSource(`${API_URL}/api/logs/stream?${params}`)
      
      eventSource.addEventListener('log', (event) => {
        const newLog = JSON.parse(event.data)
        setLogs(prev => [newLog, ...prev.slice(0, 199)])
        setNewLogIds(prev => new Set([...prev, newLog.id]))
        
        // Clear "new" status after animation
        setTimeout(() => {
          setNewLogIds(prev => {
            const next = new Set(prev)
            next.delete(newLog.id)
            return next
          })
        }, 2000)
      })

      eventSource.onerror = () => {
        eventSource.close()
        setStreaming(false)
      }

      eventSourceRef.current = eventSource
      setStreaming(true)
    }
  }

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close()
      }
    }
  }, [])

  const clearFilters = () => {
    setFilters({ service_name: '', level: '', search: '' })
  }

  const hasActiveFilters = filters.service_name || filters.level || filters.search

  return (
    <div className="h-screen flex flex-col">
      {/* Header */}
      <div className="p-6 border-b border-[var(--border-color)] bg-[var(--bg-secondary)]">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h1 className="text-2xl font-bold">Log Explorer</h1>
            <p className="text-[var(--text-secondary)]">
              {logs.length} logs • Real-time streaming {streaming ? 'active' : 'paused'}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={toggleStreaming}
              className={clsx(
                'flex items-center gap-2 px-4 py-2 rounded-lg border transition-all',
                streaming 
                  ? 'bg-green-500/20 border-green-500/30 text-green-400'
                  : 'bg-[var(--bg-elevated)] border-[var(--border-color)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
              )}
            >
              {streaming ? (
                <>
                  <Pause className="w-4 h-4" />
                  <span>Pause</span>
                  <span className="w-2 h-2 rounded-full bg-green-400 animate-pulse" />
                </>
              ) : (
                <>
                  <Play className="w-4 h-4" />
                  <span>Stream</span>
                </>
              )}
            </button>
            <button
              onClick={fetchLogs}
              disabled={loading}
              className="p-2 rounded-lg bg-[var(--bg-elevated)] border border-[var(--border-color)] hover:bg-[var(--bg-card)] transition-colors"
            >
              <RefreshCw className={clsx('w-5 h-5', loading && 'animate-spin')} />
            </button>
          </div>
        </div>

        {/* Search & Filters */}
        <div className="flex items-center gap-4">
          <div className="flex-1 relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-[var(--text-muted)]" />
            <input
              type="text"
              placeholder="Search logs..."
              value={filters.search}
              onChange={(e) => setFilters(prev => ({ ...prev, search: e.target.value }))}
              className="w-full pl-10 pr-4 py-2 bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded-lg text-[var(--text-primary)] placeholder-[var(--text-muted)] focus:outline-none focus:border-[var(--accent-green)]"
            />
          </div>
          
          <button
            onClick={() => setShowFilters(!showFilters)}
            className={clsx(
              'flex items-center gap-2 px-4 py-2 rounded-lg border transition-colors',
              showFilters || hasActiveFilters
                ? 'bg-[var(--accent-green)]/10 border-[var(--accent-green)]/30 text-[var(--accent-green)]'
                : 'bg-[var(--bg-elevated)] border-[var(--border-color)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
            )}
          >
            <Filter className="w-4 h-4" />
            <span>Filters</span>
            {hasActiveFilters && (
              <span className="w-5 h-5 rounded-full bg-[var(--accent-green)] text-white text-xs flex items-center justify-center">
                {[filters.service_name, filters.level].filter(Boolean).length}
              </span>
            )}
          </button>
        </div>

        {/* Filter Panel */}
        {showFilters && (
          <div className="mt-4 p-4 bg-[var(--bg-elevated)] rounded-lg border border-[var(--border-color)] flex items-center gap-4">
            <div className="flex-1">
              <label className="block text-xs text-[var(--text-muted)] mb-1">Service</label>
              <select
                value={filters.service_name}
                onChange={(e) => setFilters(prev => ({ ...prev, service_name: e.target.value }))}
                className="w-full px-3 py-2 bg-[var(--bg-card)] border border-[var(--border-color)] rounded-lg text-[var(--text-primary)] focus:outline-none"
              >
                <option value="">All Services</option>
                {services.map(s => (
                  <option key={s.name} value={s.name}>{s.name}</option>
                ))}
              </select>
            </div>
            
            <div className="flex-1">
              <label className="block text-xs text-[var(--text-muted)] mb-1">Level</label>
              <select
                value={filters.level}
                onChange={(e) => setFilters(prev => ({ ...prev, level: e.target.value }))}
                className="w-full px-3 py-2 bg-[var(--bg-card)] border border-[var(--border-color)] rounded-lg text-[var(--text-primary)] focus:outline-none"
              >
                <option value="">All Levels</option>
                {LOG_LEVELS.map(level => (
                  <option key={level} value={level}>{level}</option>
                ))}
              </select>
            </div>

            {hasActiveFilters && (
              <button
                onClick={clearFilters}
                className="flex items-center gap-1 px-3 py-2 text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                <X className="w-4 h-4" />
                Clear
              </button>
            )}
          </div>
        )}
      </div>

      {/* Log List */}
      <div className="flex-1 overflow-y-auto bg-[var(--bg-card)]">
        {loading && logs.length === 0 ? (
          <div className="flex items-center justify-center h-64">
            <RefreshCw className="w-8 h-8 text-[var(--text-muted)] animate-spin" />
          </div>
        ) : logs.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-64 text-[var(--text-muted)]">
            <Search className="w-12 h-12 mb-4 opacity-50" />
            <p>No logs found</p>
            {hasActiveFilters && (
              <button
                onClick={clearFilters}
                className="mt-2 text-[var(--accent-green)] hover:underline"
              >
                Clear filters
              </button>
            )}
          </div>
        ) : (
          <div className="font-mono-logs">
            {logs.map(log => (
              <LogEntry 
                key={log.id} 
                log={log} 
                isNew={newLogIds.has(log.id)}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

export default Logs
