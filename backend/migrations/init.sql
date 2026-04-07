-- IntelliLog Database Schema
-- PostgreSQL with TimescaleDB extension

-- Enable TimescaleDB
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;

-- Services table
CREATE TABLE IF NOT EXISTS services (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) UNIQUE NOT NULL,
    description TEXT,
    alert_email VARCHAR(255),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Log entries table (hypertable for time-series)
CREATE TABLE IF NOT EXISTS log_entries (
    id BIGSERIAL,
    timestamp TIMESTAMPTZ NOT NULL,
    service_id INTEGER REFERENCES services(id),
    service_name VARCHAR(255) NOT NULL,
    level VARCHAR(20) NOT NULL,
    message TEXT NOT NULL,
    metadata JSONB DEFAULT '{}',
    trace_id VARCHAR(64),
    span_id VARCHAR(32),
    processed_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (id, timestamp)
);

-- Convert to hypertable for efficient time-series queries
SELECT create_hypertable('log_entries', 'timestamp', if_not_exists => TRUE);

-- Create compression policy (compress chunks older than 7 days)
ALTER TABLE log_entries SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'service_name, level'
);

SELECT add_compression_policy('log_entries', INTERVAL '7 days', if_not_exists => TRUE);

-- Retention policy (drop data older than 30 days)
SELECT add_retention_policy('log_entries', INTERVAL '30 days', if_not_exists => TRUE);

-- Anomalies table
CREATE TABLE IF NOT EXISTS anomalies (
    id BIGSERIAL,
    timestamp TIMESTAMPTZ NOT NULL,
    service_id INTEGER REFERENCES services(id),
    service_name VARCHAR(255) NOT NULL,
    anomaly_score FLOAT NOT NULL,
    severity VARCHAR(20) NOT NULL,
    log_entry_ids BIGINT[] DEFAULT '{}',
    features JSONB DEFAULT '{}',
    root_cause_summary TEXT,
    status VARCHAR(20) DEFAULT 'open',
    acknowledged_by VARCHAR(255),
    acknowledged_at TIMESTAMPTZ,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (id, timestamp)
);

SELECT create_hypertable('anomalies', 'timestamp', if_not_exists => TRUE);

-- Alerts table
CREATE TABLE IF NOT EXISTS alerts (
    id BIGSERIAL PRIMARY KEY,
    anomaly_id BIGINT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    service_name VARCHAR(255) NOT NULL,
    alert_type VARCHAR(50) NOT NULL,
    recipient VARCHAR(255) NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    status VARCHAR(20) DEFAULT 'pending',
    sent_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Metrics aggregation table (continuous aggregate)
CREATE TABLE IF NOT EXISTS log_metrics (
    bucket TIMESTAMPTZ NOT NULL,
    service_name VARCHAR(255) NOT NULL,
    level VARCHAR(20) NOT NULL,
    log_count BIGINT NOT NULL,
    error_rate FLOAT,
    avg_message_length FLOAT,
    PRIMARY KEY (bucket, service_name, level)
);

SELECT create_hypertable('log_metrics', 'bucket', if_not_exists => TRUE);

-- Create continuous aggregate for log volume metrics
CREATE MATERIALIZED VIEW IF NOT EXISTS log_volume_hourly
WITH (timescaledb.continuous) AS
SELECT 
    time_bucket('1 hour', timestamp) AS bucket,
    service_name,
    level,
    COUNT(*) AS log_count,
    AVG(LENGTH(message)) AS avg_message_length
FROM log_entries
GROUP BY bucket, service_name, level
WITH NO DATA;

-- Refresh policy for continuous aggregate
SELECT add_continuous_aggregate_policy('log_volume_hourly',
    start_offset => INTERVAL '3 hours',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour',
    if_not_exists => TRUE
);

-- Real-time aggregate for minute-level metrics
CREATE MATERIALIZED VIEW IF NOT EXISTS log_volume_minute
WITH (timescaledb.continuous) AS
SELECT 
    time_bucket('1 minute', timestamp) AS bucket,
    service_name,
    level,
    COUNT(*) AS log_count
FROM log_entries
GROUP BY bucket, service_name, level
WITH NO DATA;

SELECT add_continuous_aggregate_policy('log_volume_minute',
    start_offset => INTERVAL '10 minutes',
    end_offset => INTERVAL '1 minute',
    schedule_interval => INTERVAL '1 minute',
    if_not_exists => TRUE
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_log_entries_service ON log_entries (service_name, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_log_entries_level ON log_entries (level, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_log_entries_trace ON log_entries (trace_id) WHERE trace_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_anomalies_service ON anomalies (service_name, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_anomalies_status ON anomalies (status, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_anomaly ON alerts (anomaly_id);
CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts (status, timestamp DESC);

-- Insert some default services
INSERT INTO services (name, description, alert_email) VALUES 
    ('api-gateway', 'Main API Gateway Service', 'oncall-gateway@example.com'),
    ('auth-service', 'Authentication Service', 'oncall-auth@example.com'),
    ('user-service', 'User Management Service', 'oncall-users@example.com'),
    ('payment-service', 'Payment Processing Service', 'oncall-payments@example.com'),
    ('notification-service', 'Notification Delivery Service', 'oncall-notifications@example.com')
ON CONFLICT (name) DO NOTHING;

-- Function to update service timestamp
CREATE OR REPLACE FUNCTION update_service_timestamp()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger for service updates
DROP TRIGGER IF EXISTS trigger_update_service_timestamp ON services;
CREATE TRIGGER trigger_update_service_timestamp
    BEFORE UPDATE ON services
    FOR EACH ROW
    EXECUTE FUNCTION update_service_timestamp();
