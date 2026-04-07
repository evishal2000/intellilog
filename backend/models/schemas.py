"""
IntelliLog Data Models
Pydantic schemas for API request/response validation
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class LogLevel(str, Enum):
    """Log severity levels."""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class AnomalySeverity(str, Enum):
    """Anomaly severity levels."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AnomalyStatus(str, Enum):
    """Anomaly status values."""
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    FALSE_POSITIVE = "false_positive"


class AlertStatus(str, Enum):
    """Alert delivery status."""
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class AlertType(str, Enum):
    """Alert notification types."""
    EMAIL = "email"
    SLACK = "slack"
    WEBHOOK = "webhook"


# ============ Log Models ============

class LogEntryCreate(BaseModel):
    """Schema for creating a new log entry."""
    timestamp: Optional[datetime] = None
    service_name: str = Field(..., min_length=1, max_length=255)
    level: LogLevel = LogLevel.INFO
    message: str = Field(..., min_length=1)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    trace_id: Optional[str] = Field(None, max_length=64)
    span_id: Optional[str] = Field(None, max_length=32)
    
    @field_validator('timestamp', mode='before')
    @classmethod
    def set_timestamp(cls, v):
        return v or datetime.utcnow()


class LogEntryResponse(BaseModel):
    """Schema for log entry responses."""
    id: int
    timestamp: datetime
    service_name: str
    level: LogLevel
    message: str
    metadata: Dict[str, Any]
    trace_id: Optional[str]
    span_id: Optional[str]
    processed_at: datetime
    
    class Config:
        from_attributes = True


class LogBatchCreate(BaseModel):
    """Schema for batch log ingestion."""
    logs: List[LogEntryCreate] = Field(..., min_length=1, max_length=1000)


class LogQueryParams(BaseModel):
    """Query parameters for log search."""
    service_name: Optional[str] = None
    level: Optional[LogLevel] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    search: Optional[str] = None
    trace_id: Optional[str] = None
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


# ============ Anomaly Models ============

class AnomalyFeatures(BaseModel):
    """Features used for anomaly detection."""
    log_rate: float = Field(..., description="Logs per second")
    error_rate: float = Field(..., description="Ratio of error logs")
    message_entropy: float = Field(..., description="Message diversity score")
    unique_messages: int = Field(..., description="Count of unique messages")
    avg_message_length: float = Field(..., description="Average message length")
    time_bucket: str = Field(..., description="Time window for aggregation")


class AnomalyCreate(BaseModel):
    """Schema for creating an anomaly record."""
    service_name: str
    anomaly_score: float = Field(..., ge=0, le=1)
    severity: AnomalySeverity
    log_entry_ids: List[int] = Field(default_factory=list)
    features: AnomalyFeatures
    root_cause_summary: Optional[str] = None


class AnomalyResponse(BaseModel):
    """Schema for anomaly responses."""
    id: int
    timestamp: datetime
    service_name: str
    anomaly_score: float
    severity: AnomalySeverity
    log_entry_ids: List[int]
    features: Dict[str, Any]
    root_cause_summary: Optional[str]
    status: AnomalyStatus
    acknowledged_by: Optional[str]
    acknowledged_at: Optional[datetime]
    resolved_at: Optional[datetime]
    created_at: datetime
    
    class Config:
        from_attributes = True


class AnomalyUpdate(BaseModel):
    """Schema for updating anomaly status."""
    status: AnomalyStatus
    acknowledged_by: Optional[str] = None
    root_cause_summary: Optional[str] = None


# ============ Alert Models ============

class AlertCreate(BaseModel):
    """Schema for creating an alert."""
    anomaly_id: int
    service_name: str
    alert_type: AlertType
    recipient: str
    subject: str
    body: str


class AlertResponse(BaseModel):
    """Schema for alert responses."""
    id: int
    anomaly_id: int
    timestamp: datetime
    service_name: str
    alert_type: AlertType
    recipient: str
    subject: str
    body: str
    status: AlertStatus
    sent_at: Optional[datetime]
    error_message: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


# ============ Service Models ============

class ServiceCreate(BaseModel):
    """Schema for creating a service."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    alert_email: Optional[str] = None


class ServiceResponse(BaseModel):
    """Schema for service responses."""
    id: int
    name: str
    description: Optional[str]
    alert_email: Optional[str]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class ServiceUpdate(BaseModel):
    """Schema for updating a service."""
    description: Optional[str] = None
    alert_email: Optional[str] = None


# ============ Metrics Models ============

class LogVolumeMetric(BaseModel):
    """Log volume metrics for a time bucket."""
    timestamp: datetime
    service_name: str
    level: LogLevel
    count: int


class ServiceMetrics(BaseModel):
    """Aggregated metrics for a service."""
    service_name: str
    total_logs: int
    error_count: int
    warning_count: int
    error_rate: float
    anomaly_count: int
    last_anomaly_at: Optional[datetime]
    time_range: str


class SystemMetrics(BaseModel):
    """Overall system metrics."""
    total_services: int
    total_logs_24h: int
    total_anomalies_24h: int
    total_alerts_24h: int
    active_anomalies: int
    services_with_anomalies: List[str]
    log_rate_per_second: float


class TimeSeriesPoint(BaseModel):
    """Single point in a time series."""
    timestamp: datetime
    value: float
    label: Optional[str] = None


class TimeSeriesData(BaseModel):
    """Time series data for charts."""
    metric_name: str
    data: List[TimeSeriesPoint]
    aggregation: str = "sum"
    interval: str = "1m"


# ============ Inference Models ============

class InferenceRequest(BaseModel):
    """Request for anomaly inference on logs."""
    logs: List[LogEntryCreate]
    service_name: str


class InferenceResponse(BaseModel):
    """Response from anomaly inference."""
    service_name: str
    is_anomaly: bool
    anomaly_score: float
    severity: Optional[AnomalySeverity]
    features: AnomalyFeatures
    contributing_factors: List[str]


# ============ WebSocket/SSE Models ============

class StreamEvent(BaseModel):
    """Event for real-time streaming."""
    event_type: str
    data: Dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.utcnow)
