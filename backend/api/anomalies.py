"""
IntelliLog Anomalies API
REST endpoints for anomaly detection and management
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
import structlog
import json

from database import get_db
from models.schemas import (
    AnomalyResponse,
    AnomalyUpdate,
    AnomalyStatus,
    AnomalySeverity,
    InferenceRequest,
    InferenceResponse,
    AnomalyFeatures,
)
from ml.anomaly_detector import AnomalyDetector

logger = structlog.get_logger(__name__)
router = APIRouter()

# Initialize anomaly detector
anomaly_detector = AnomalyDetector()


@router.get("/", response_model=List[AnomalyResponse])
async def get_anomalies(
    service_name: Optional[str] = Query(None, description="Filter by service name"),
    status: Optional[AnomalyStatus] = Query(None, description="Filter by status"),
    severity: Optional[AnomalySeverity] = Query(None, description="Filter by severity"),
    start_time: Optional[datetime] = Query(None, description="Start of time range"),
    end_time: Optional[datetime] = Query(None, description="End of time range"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db)
):
    """
    Query detected anomalies with filtering and pagination.
    """
    conditions = ["1=1"]
    params = {"limit": limit, "offset": offset}
    
    if service_name:
        conditions.append("service_name = :service_name")
        params["service_name"] = service_name
    
    if status:
        conditions.append("status = :status")
        params["status"] = status.value
    
    if severity:
        conditions.append("severity = :severity")
        params["severity"] = severity.value
    
    if start_time:
        conditions.append("timestamp >= :start_time")
        params["start_time"] = start_time
    
    if end_time:
        conditions.append("timestamp <= :end_time")
        params["end_time"] = end_time
    
    where_clause = " AND ".join(conditions)
    
    query = text(f"""
        SELECT id, timestamp, service_name, anomaly_score, severity,
               log_entry_ids, features, root_cause_summary, status,
               acknowledged_by, acknowledged_at, resolved_at, created_at
        FROM anomalies
        WHERE {where_clause}
        ORDER BY timestamp DESC
        LIMIT :limit OFFSET :offset
    """)
    
    result = await db.execute(query, params)
    rows = result.fetchall()
    
    return [
        AnomalyResponse(
            id=row.id,
            timestamp=row.timestamp,
            service_name=row.service_name,
            anomaly_score=row.anomaly_score,
            severity=AnomalySeverity(row.severity),
            log_entry_ids=row.log_entry_ids or [],
            features=json.loads(row.features) if isinstance(row.features, str) else (row.features or {}),
            root_cause_summary=row.root_cause_summary,
            status=AnomalyStatus(row.status),
            acknowledged_by=row.acknowledged_by,
            acknowledged_at=row.acknowledged_at,
            resolved_at=row.resolved_at,
            created_at=row.created_at
        )
        for row in rows
    ]


@router.get("/active", response_model=List[AnomalyResponse])
async def get_active_anomalies(
    db: AsyncSession = Depends(get_db)
):
    """
    Get all active (unresolved) anomalies.
    """
    query = text("""
        SELECT id, timestamp, service_name, anomaly_score, severity,
               log_entry_ids, features, root_cause_summary, status,
               acknowledged_by, acknowledged_at, resolved_at, created_at
        FROM anomalies
        WHERE status IN ('open', 'acknowledged')
        ORDER BY 
            CASE severity 
                WHEN 'critical' THEN 1 
                WHEN 'high' THEN 2 
                WHEN 'medium' THEN 3 
                ELSE 4 
            END,
            timestamp DESC
        LIMIT 100
    """)
    
    result = await db.execute(query)
    rows = result.fetchall()
    
    return [
        AnomalyResponse(
            id=row.id,
            timestamp=row.timestamp,
            service_name=row.service_name,
            anomaly_score=row.anomaly_score,
            severity=AnomalySeverity(row.severity),
            log_entry_ids=row.log_entry_ids or [],
            features=json.loads(row.features) if isinstance(row.features, str) else (row.features or {}),
            root_cause_summary=row.root_cause_summary,
            status=AnomalyStatus(row.status),
            acknowledged_by=row.acknowledged_by,
            acknowledged_at=row.acknowledged_at,
            resolved_at=row.resolved_at,
            created_at=row.created_at
        )
        for row in rows
    ]


@router.get("/stats")
async def get_anomaly_stats(
    hours: int = Query(24, ge=1, le=168, description="Hours to look back"),
    db: AsyncSession = Depends(get_db)
):
    """
    Get anomaly statistics for the specified time period.
    """
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    
    query = text("""
        SELECT 
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE severity = 'critical') as critical_count,
            COUNT(*) FILTER (WHERE severity = 'high') as high_count,
            COUNT(*) FILTER (WHERE severity = 'medium') as medium_count,
            COUNT(*) FILTER (WHERE severity = 'low') as low_count,
            COUNT(*) FILTER (WHERE status = 'open') as open_count,
            COUNT(*) FILTER (WHERE status = 'acknowledged') as acknowledged_count,
            COUNT(*) FILTER (WHERE status = 'resolved') as resolved_count,
            AVG(anomaly_score) as avg_score,
            MAX(anomaly_score) as max_score
        FROM anomalies
        WHERE timestamp >= :since
    """)
    
    result = await db.execute(query, {"since": since})
    row = result.fetchone()
    
    # Get by-service breakdown
    service_query = text("""
        SELECT service_name, COUNT(*) as count
        FROM anomalies
        WHERE timestamp >= :since
        GROUP BY service_name
        ORDER BY count DESC
        LIMIT 10
    """)
    
    service_result = await db.execute(service_query, {"since": since})
    by_service = {r.service_name: r.count for r in service_result.fetchall()}
    
    return {
        "period_hours": hours,
        "total": row.total,
        "by_severity": {
            "critical": row.critical_count,
            "high": row.high_count,
            "medium": row.medium_count,
            "low": row.low_count
        },
        "by_status": {
            "open": row.open_count,
            "acknowledged": row.acknowledged_count,
            "resolved": row.resolved_count
        },
        "avg_score": round(row.avg_score or 0, 3),
        "max_score": round(row.max_score or 0, 3),
        "by_service": by_service
    }


@router.get("/{anomaly_id}", response_model=AnomalyResponse)
async def get_anomaly(
    anomaly_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get a specific anomaly by ID with full details.
    """
    query = text("""
        SELECT id, timestamp, service_name, anomaly_score, severity,
               log_entry_ids, features, root_cause_summary, status,
               acknowledged_by, acknowledged_at, resolved_at, created_at
        FROM anomalies
        WHERE id = :anomaly_id
    """)
    
    result = await db.execute(query, {"anomaly_id": anomaly_id})
    row = result.fetchone()
    
    if not row:
        raise HTTPException(status_code=404, detail="Anomaly not found")
    
    return AnomalyResponse(
        id=row.id,
        timestamp=row.timestamp,
        service_name=row.service_name,
        anomaly_score=row.anomaly_score,
        severity=AnomalySeverity(row.severity),
        log_entry_ids=row.log_entry_ids or [],
        features=json.loads(row.features) if isinstance(row.features, str) else (row.features or {}),
        root_cause_summary=row.root_cause_summary,
        status=AnomalyStatus(row.status),
        acknowledged_by=row.acknowledged_by,
        acknowledged_at=row.acknowledged_at,
        resolved_at=row.resolved_at,
        created_at=row.created_at
    )


@router.patch("/{anomaly_id}", response_model=AnomalyResponse)
async def update_anomaly(
    anomaly_id: int,
    update: AnomalyUpdate,
    db: AsyncSession = Depends(get_db)
):
    """
    Update an anomaly's status or details.
    """
    # Build update query
    updates = ["status = :status"]
    params = {"anomaly_id": anomaly_id, "status": update.status.value}
    
    if update.acknowledged_by:
        updates.append("acknowledged_by = :acknowledged_by")
        params["acknowledged_by"] = update.acknowledged_by
    
    if update.status == AnomalyStatus.ACKNOWLEDGED:
        updates.append("acknowledged_at = :acknowledged_at")
        params["acknowledged_at"] = datetime.now(timezone.utc)
    
    if update.status == AnomalyStatus.RESOLVED:
        updates.append("resolved_at = :resolved_at")
        params["resolved_at"] = datetime.now(timezone.utc)
    
    if update.root_cause_summary:
        updates.append("root_cause_summary = :root_cause_summary")
        params["root_cause_summary"] = update.root_cause_summary
    
    set_clause = ", ".join(updates)
    
    query = text(f"""
        UPDATE anomalies
        SET {set_clause}
        WHERE id = :anomaly_id
        RETURNING id, timestamp, service_name, anomaly_score, severity,
                  log_entry_ids, features, root_cause_summary, status,
                  acknowledged_by, acknowledged_at, resolved_at, created_at
    """)
    
    result = await db.execute(query, params)
    row = result.fetchone()
    await db.commit()
    
    if not row:
        raise HTTPException(status_code=404, detail="Anomaly not found")
    
    logger.info(
        "anomaly_updated",
        anomaly_id=anomaly_id,
        status=update.status.value
    )
    
    return AnomalyResponse(
        id=row.id,
        timestamp=row.timestamp,
        service_name=row.service_name,
        anomaly_score=row.anomaly_score,
        severity=AnomalySeverity(row.severity),
        log_entry_ids=row.log_entry_ids or [],
        features=json.loads(row.features) if isinstance(row.features, str) else (row.features or {}),
        root_cause_summary=row.root_cause_summary,
        status=AnomalyStatus(row.status),
        acknowledged_by=row.acknowledged_by,
        acknowledged_at=row.acknowledged_at,
        resolved_at=row.resolved_at,
        created_at=row.created_at
    )


@router.post("/inference", response_model=InferenceResponse)
async def run_inference(
    request: InferenceRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Run anomaly inference on a batch of logs.
    
    This endpoint allows real-time anomaly detection without
    going through the Kafka pipeline.
    """
    result = await anomaly_detector.detect(
        logs=[log.model_dump() for log in request.logs],
        service_name=request.service_name
    )
    
    return InferenceResponse(
        service_name=request.service_name,
        is_anomaly=result["is_anomaly"],
        anomaly_score=result["anomaly_score"],
        severity=AnomalySeverity(result["severity"]) if result["is_anomaly"] else None,
        features=AnomalyFeatures(**result["features"]),
        contributing_factors=result["contributing_factors"]
    )


@router.get("/{anomaly_id}/logs")
async def get_anomaly_logs(
    anomaly_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get the log entries associated with an anomaly.
    """
    # First get the anomaly to get log IDs
    anomaly_query = text("""
        SELECT log_entry_ids
        FROM anomalies
        WHERE id = :anomaly_id
    """)
    
    result = await db.execute(anomaly_query, {"anomaly_id": anomaly_id})
    row = result.fetchone()
    
    if not row:
        raise HTTPException(status_code=404, detail="Anomaly not found")
    
    log_ids = row.log_entry_ids or []
    
    if not log_ids:
        return []
    
    # Get the actual log entries
    logs_query = text("""
        SELECT id, timestamp, service_name, level, message, 
               metadata, trace_id, span_id, processed_at
        FROM log_entries
        WHERE id = ANY(:log_ids)
        ORDER BY timestamp DESC
    """)
    
    logs_result = await db.execute(logs_query, {"log_ids": log_ids})
    logs = logs_result.fetchall()
    
    return [
        {
            "id": log.id,
            "timestamp": log.timestamp.isoformat(),
            "service_name": log.service_name,
            "level": log.level,
            "message": log.message,
            "metadata": json.loads(log.metadata) if isinstance(log.metadata, str) else log.metadata,
            "trace_id": log.trace_id,
            "span_id": log.span_id
        }
        for log in logs
    ]
