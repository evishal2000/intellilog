import React, { useState, useEffect } from 'react'
import {
  Server,
  Plus,
  Settings,
  Trash2,
  Activity,
  AlertTriangle,
  Mail,
  X,
  RefreshCw
} from 'lucide-react'
import { format, parseISO } from 'date-fns'
import { clsx } from 'clsx'

const API_URL = import.meta.env.VITE_API_URL || ''

const statusColors = {
  healthy: 'bg-green-500',
  warning: 'bg-yellow-500',
  critical: 'bg-red-500',
  unknown: 'bg-gray-500'
}

function ServiceCard({ service, stats, onEdit, onDelete }) {
  const [showStats, setShowStats] = useState(false)
  const status = stats?.status || 'unknown'

  return (
    <div className="bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)] overflow-hidden card-hover">
      {/* Header */}
      <div className="p-4 border-b border-[var(--border-color)]">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-3">
            <div className={clsx(
              'w-3 h-3 rounded-full',
              statusColors[status],
              status === 'critical' && 'animate-pulse'
            )} />
            <div>
              <h3 className="font-semibold">{service.name}</h3>
              <p className="text-xs text-[var(--text-muted)]">
                Created {format(parseISO(service.created_at), 'MMM d, yyyy')}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1">
            <button
              onClick={() => onEdit(service)}
              className="p-2 rounded-lg hover:bg-[var(--bg-elevated)] transition-colors"
            >
              <Settings className="w-4 h-4 text-[var(--text-muted)]" />
            </button>
            <button
              onClick={() => onDelete(service.name)}
              className="p-2 rounded-lg hover:bg-red-500/10 transition-colors"
            >
              <Trash2 className="w-4 h-4 text-red-400" />
            </button>
          </div>
        </div>
      </div>

      {/* Body */}
      <div className="p-4">
        {service.description && (
          <p className="text-sm text-[var(--text-secondary)] mb-4">
            {service.description}
          </p>
        )}

        {service.alert_email && (
          <div className="flex items-center gap-2 text-sm text-[var(--text-muted)] mb-4">
            <Mail className="w-4 h-4" />
            <span>{service.alert_email}</span>
          </div>
        )}

        {/* Stats Preview */}
        {stats && (
          <div className="grid grid-cols-3 gap-3 text-center">
            <div className="bg-[var(--bg-elevated)] p-3 rounded-lg">
              <p className="text-xs text-[var(--text-muted)]">Logs/hr</p>
              <p className="text-lg font-semibold">{stats.log_count}</p>
            </div>
            <div className="bg-[var(--bg-elevated)] p-3 rounded-lg">
              <p className="text-xs text-[var(--text-muted)]">Error Rate</p>
              <p className={clsx(
                'text-lg font-semibold',
                stats.error_rate > 5 && 'text-red-400'
              )}>
                {stats.error_rate}%
              </p>
            </div>
            <div className="bg-[var(--bg-elevated)] p-3 rounded-lg">
              <p className="text-xs text-[var(--text-muted)]">Anomalies</p>
              <p className={clsx(
                'text-lg font-semibold',
                stats.anomaly_count > 0 && 'text-red-400'
              )}>
                {stats.anomaly_count}
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

function ServiceModal({ service, onClose, onSave }) {
  const [formData, setFormData] = useState({
    name: service?.name || '',
    description: service?.description || '',
    alert_email: service?.alert_email || ''
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const isNew = !service

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSaving(true)
    setError('')

    try {
      const url = isNew 
        ? `${API_URL}/api/services/`
        : `${API_URL}/api/services/${service.name}`
      
      const res = await fetch(url, {
        method: isNew ? 'POST' : 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(isNew ? formData : {
          description: formData.description,
          alert_email: formData.alert_email
        })
      })

      if (res.ok) {
        onSave()
        onClose()
      } else {
        const data = await res.json()
        setError(data.detail || 'Failed to save service')
      }
    } catch (err) {
      setError('Network error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-8">
      <div className="bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)] w-full max-w-md">
        <div className="p-6 border-b border-[var(--border-color)] flex items-center justify-between">
          <h2 className="text-xl font-bold">
            {isNew ? 'Add Service' : 'Edit Service'}
          </h2>
          <button onClick={onClose} className="p-2 hover:bg-[var(--bg-elevated)] rounded-lg">
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className="p-3 bg-red-500/10 border border-red-500/30 rounded-lg text-red-400 text-sm">
              {error}
            </div>
          )}

          <div>
            <label className="block text-sm text-[var(--text-muted)] mb-1">
              Service Name *
            </label>
            <input
              type="text"
              value={formData.name}
              onChange={(e) => setFormData(prev => ({ ...prev, name: e.target.value }))}
              disabled={!isNew}
              required
              className="w-full px-3 py-2 bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded-lg text-[var(--text-primary)] focus:outline-none focus:border-[var(--accent-green)] disabled:opacity-50"
              placeholder="e.g., api-gateway"
            />
          </div>

          <div>
            <label className="block text-sm text-[var(--text-muted)] mb-1">
              Description
            </label>
            <textarea
              value={formData.description}
              onChange={(e) => setFormData(prev => ({ ...prev, description: e.target.value }))}
              rows={3}
              className="w-full px-3 py-2 bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded-lg text-[var(--text-primary)] focus:outline-none focus:border-[var(--accent-green)] resize-none"
              placeholder="Brief description of this service"
            />
          </div>

          <div>
            <label className="block text-sm text-[var(--text-muted)] mb-1">
              Alert Email
            </label>
            <input
              type="email"
              value={formData.alert_email}
              onChange={(e) => setFormData(prev => ({ ...prev, alert_email: e.target.value }))}
              className="w-full px-3 py-2 bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded-lg text-[var(--text-primary)] focus:outline-none focus:border-[var(--accent-green)]"
              placeholder="oncall@example.com"
            />
            <p className="text-xs text-[var(--text-muted)] mt-1">
              Anomaly alerts will be sent to this email
            </p>
          </div>

          <div className="flex justify-end gap-3 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="flex items-center gap-2 px-4 py-2 bg-[var(--accent-green)] text-white rounded-lg hover:bg-[var(--accent-green)]/80 disabled:opacity-50"
            >
              {saving && <RefreshCw className="w-4 h-4 animate-spin" />}
              {isNew ? 'Create Service' : 'Save Changes'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function Services() {
  const [services, setServices] = useState([])
  const [healthData, setHealthData] = useState([])
  const [loading, setLoading] = useState(true)
  const [showModal, setShowModal] = useState(false)
  const [editService, setEditService] = useState(null)

  const fetchData = async () => {
    try {
      const [servicesRes, healthRes] = await Promise.all([
        fetch(`${API_URL}/api/services/`),
        fetch(`${API_URL}/api/metrics/health`)
      ])

      if (servicesRes.ok) setServices(await servicesRes.json())
      if (healthRes.ok) setHealthData((await healthRes.json()).services || [])
    } catch (error) {
      console.error('Failed to fetch services:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchData()
    const interval = setInterval(fetchData, 30000)
    return () => clearInterval(interval)
  }, [])

  const handleDelete = async (serviceName) => {
    if (!confirm(`Delete service "${serviceName}"?`)) return

    try {
      const res = await fetch(`${API_URL}/api/services/${serviceName}`, {
        method: 'DELETE'
      })
      if (res.ok) {
        fetchData()
      }
    } catch (error) {
      console.error('Failed to delete service:', error)
    }
  }

  const getServiceStats = (serviceName) => {
    return healthData.find(h => h.service_name === serviceName)
  }

  return (
    <div className="p-8">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold">Services</h1>
          <p className="text-[var(--text-secondary)]">
            Manage monitored services and alert recipients
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={fetchData}
            disabled={loading}
            className="p-2 bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded-lg hover:bg-[var(--bg-card)] transition-colors"
          >
            <RefreshCw className={clsx('w-5 h-5', loading && 'animate-spin')} />
          </button>
          <button
            onClick={() => {
              setEditService(null)
              setShowModal(true)
            }}
            className="flex items-center gap-2 px-4 py-2 bg-[var(--accent-green)] text-white rounded-lg hover:bg-[var(--accent-green)]/80 transition-colors"
          >
            <Plus className="w-4 h-4" />
            Add Service
          </button>
        </div>
      </div>

      {/* Summary */}
      <div className="grid grid-cols-4 gap-4 mb-6">
        <div className="bg-[var(--bg-card)] rounded-lg border border-[var(--border-color)] p-4">
          <div className="flex items-center gap-2 text-[var(--text-muted)] mb-2">
            <Server className="w-4 h-4" />
            <span className="text-sm">Total Services</span>
          </div>
          <p className="text-3xl font-bold">{services.length}</p>
        </div>
        <div className="bg-green-500/10 border border-green-500/30 rounded-lg p-4">
          <div className="flex items-center gap-2 text-green-400 mb-2">
            <Activity className="w-4 h-4" />
            <span className="text-sm">Healthy</span>
          </div>
          <p className="text-3xl font-bold text-green-400">
            {healthData.filter(h => h.status === 'healthy').length}
          </p>
        </div>
        <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-4">
          <div className="flex items-center gap-2 text-yellow-400 mb-2">
            <AlertTriangle className="w-4 h-4" />
            <span className="text-sm">Warning</span>
          </div>
          <p className="text-3xl font-bold text-yellow-400">
            {healthData.filter(h => h.status === 'warning').length}
          </p>
        </div>
        <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-4">
          <div className="flex items-center gap-2 text-red-400 mb-2">
            <AlertTriangle className="w-4 h-4" />
            <span className="text-sm">Critical</span>
          </div>
          <p className="text-3xl font-bold text-red-400">
            {healthData.filter(h => h.status === 'critical').length}
          </p>
        </div>
      </div>

      {/* Service Grid */}
      {loading ? (
        <div className="flex items-center justify-center h-64">
          <RefreshCw className="w-8 h-8 text-[var(--text-muted)] animate-spin" />
        </div>
      ) : services.length === 0 ? (
        <div className="text-center py-16 bg-[var(--bg-card)] rounded-xl border border-[var(--border-color)]">
          <Server className="w-12 h-12 text-[var(--text-muted)] mx-auto mb-4 opacity-50" />
          <p className="text-[var(--text-muted)] mb-4">No services registered</p>
          <button
            onClick={() => setShowModal(true)}
            className="inline-flex items-center gap-2 px-4 py-2 bg-[var(--accent-green)] text-white rounded-lg"
          >
            <Plus className="w-4 h-4" />
            Add Your First Service
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-3 gap-6">
          {services.map(service => (
            <ServiceCard
              key={service.id}
              service={service}
              stats={getServiceStats(service.name)}
              onEdit={(s) => {
                setEditService(s)
                setShowModal(true)
              }}
              onDelete={handleDelete}
            />
          ))}
        </div>
      )}

      {/* Modal */}
      {showModal && (
        <ServiceModal
          service={editService}
          onClose={() => {
            setShowModal(false)
            setEditService(null)
          }}
          onSave={fetchData}
        />
      )}
    </div>
  )
}

export default Services
