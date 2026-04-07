"""
IntelliLog Alerts API
REST endpoints for alert management
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from database import get_db
from models.schemas import (
    AlertResponse,
    AlertStatus,
    AlertType,
)

logger = structlog.get_logger(__name__)
router = APIRouter()


@router.get("/", response_model=List[AlertResponse])
async def get_alerts(
    service_name: Optional[str] = Query(None, description="Filter by service name"),
    status: Optional[AlertStatus] = Query(None, description="Filter by status"),
    alert_type: Optional[AlertType] = Query(None, description="Filter by alert type"),
    start_time: Optional[datetime] = Query(None, description="Start of time range"),
    end_time: Optional[datetime] = Query(None, description="End of time range"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db)
):
    """
    Query alerts with filtering and pagination.
    """
    conditions = ["1=1"]
    params = {"limit": limit, "offset": offset}
    
    if service_name:
        conditions.append("service_name = :service_name")
        params["service_name"] = service_name
    
    if status:
        conditions.append("status = :status")
        params["status"] = status.value
    
    if alert_type:
        conditions.append("alert_type = :alert_type")
        params["alert_type"] = alert_type.value
    
    if start_time:
        conditions.append("timestamp >= :start_time")
        params["start_time"] = start_time
    
    if end_time:
        conditions.append("timestamp <= :end_time")
        params["end_time"] = end_time
    
    where_clause = " AND ".join(conditions)
    
    query = text(f"""
        SELECT id, anomaly_id, timestamp, service_name, alert_type,
               recipient, subject, body, status, sent_at, error_message, created_at
        FROM alerts
        WHERE {where_clause}
        ORDER BY timestamp DESC
        LIMIT :limit OFFSET :offset
    """)
    
    result = await db.execute(query, params)
    rows = result.fetchall()
    
    return [
        AlertResponse(
            id=row.id,
            anomaly_id=row.anomaly_id,
            timestamp=row.timestamp,
            service_name=row.service_name,
            alert_type=AlertType(row.alert_type),
            recipient=row.recipient,
            subject=row.subject,
            body=row.body,
            status=AlertStatus(row.status),
            sent_at=row.sent_at,
            error_message=row.error_message,
            created_at=row.created_at
        )
        for row in rows
    ]


@router.get("/stats")
async def get_alert_stats(
    hours: int = Query(24, ge=1, le=168, description="Hours to look back"),
    db: AsyncSession = Depends(get_db)
):
    """
    Get alert statistics for the specified time period.
    """
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    
    query = text("""
        SELECT 
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE status = 'sent') as sent_count,
            COUNT(*) FILTER (WHERE status = 'pending') as pending_count,
            COUNT(*) FILTER (WHERE status = 'failed') as failed_count,
            COUNT(*) FILTER (WHERE alert_type = 'email') as email_count,
            COUNT(*) FILTER (WHERE alert_type = 'slack') as slack_count,
            COUNT(*) FILTER (WHERE alert_type = 'webhook') as webhook_count
        FROM alerts
        WHERE timestamp >= :since
    """)
    
    result = await db.execute(query, {"since": since})
    row = result.fetchone()
    
    # Get by-service breakdown
    service_query = text("""
        SELECT service_name, COUNT(*) as count
        FROM alerts
        WHERE timestamp >= :since
        GROUP BY service_name
        ORDER BY count DESC
        LIMIT 10
    """)
    
    service_result = await db.execute(service_query, {"since": since})
    by_service = {r.service_name: r.count for r in service_result.fetchall()}
    
    # Get hourly trend
    trend_query = text("""
        SELECT 
            date_trunc('hour', timestamp) as hour,
            COUNT(*) as count
        FROM alerts
        WHERE timestamp >= :since
        GROUP BY hour
        ORDER BY hour
    """)
    
    trend_result = await db.execute(trend_query, {"since": since})
    hourly_trend = [
        {"timestamp": r.hour.isoformat(), "count": r.count}
        for r in trend_result.fetchall()
    ]
    
    return {
        "period_hours": hours,
        "total": row.total,
        "by_status": {
            "sent": row.sent_count,
            "pending": row.pending_count,
            "failed": row.failed_count
        },
        "by_type": {
            "email": row.email_count,
            "slack": row.slack_count,
            "webhook": row.webhook_count
        },
        "by_service": by_service,
        "hourly_trend": hourly_trend
    }


@router.get("/recent")
async def get_recent_alerts(
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db)
):
    """
    Get the most recent alerts for the dashboard.
    """
    query = text("""
        SELECT id, anomaly_id, timestamp, service_name, alert_type,
               recipient, subject, status, sent_at
        FROM alerts
        ORDER BY timestamp DESC
        LIMIT :limit
    """)
    
    result = await db.execute(query, {"limit": limit})
    rows = result.fetchall()
    
    return [
        {
            "id": row.id,
            "anomaly_id": row.anomaly_id,
            "timestamp": row.timestamp.isoformat(),
            "service_name": row.service_name,
            "alert_type": row.alert_type,
            "recipient": row.recipient,
            "subject": row.subject,
            "status": row.status,
            "sent_at": row.sent_at.isoformat() if row.sent_at else None
        }
        for row in rows
    ]


@router.get("/{alert_id}", response_model=AlertResponse)
async def get_alert(
    alert_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get a specific alert by ID.
    """
    query = text("""
        SELECT id, anomaly_id, timestamp, service_name, alert_type,
               recipient, subject, body, status, sent_at, error_message, created_at
        FROM alerts
        WHERE id = :alert_id
    """)
    
    result = await db.execute(query, {"alert_id": alert_id})
    row = result.fetchone()
    
    if not row:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    return AlertResponse(
        id=row.id,
        anomaly_id=row.anomaly_id,
        timestamp=row.timestamp,
        service_name=row.service_name,
        alert_type=AlertType(row.alert_type),
        recipient=row.recipient,
        subject=row.subject,
        body=row.body,
        status=AlertStatus(row.status),
        sent_at=row.sent_at,
        error_message=row.error_message,
        created_at=row.created_at
    )


@router.post("/{alert_id}/retry")
async def retry_alert(
    alert_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Retry a failed alert.
    """
    # Reset alert status to pending
    query = text("""
        UPDATE alerts
        SET status = 'pending', error_message = NULL
        WHERE id = :alert_id AND status = 'failed'
        RETURNING id
    """)
    
    result = await db.execute(query, {"alert_id": alert_id})
    row = result.fetchone()
    await db.commit()
    
    if not row:
        raise HTTPException(
            status_code=400,
            detail="Alert not found or not in failed status"
        )
    
    logger.info("alert_retry_scheduled", alert_id=alert_id)
    
    return {"status": "scheduled", "alert_id": alert_id}
