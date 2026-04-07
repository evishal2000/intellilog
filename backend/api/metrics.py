"""
IntelliLog Metrics API
REST endpoints for system and log metrics
"""

from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from database import get_db

logger = structlog.get_logger(__name__)
router = APIRouter()


@router.get("/")
async def get_system_metrics(
    db: AsyncSession = Depends(get_db)
):
    """
    Get overall system metrics for the dashboard.
    """
    now = datetime.now(timezone.utc)
    last_24h = now - timedelta(hours=24)
    last_hour = now - timedelta(hours=1)
    
    # Get service count
    services_query = text("SELECT COUNT(DISTINCT name) as count FROM services")
    services_result = await db.execute(services_query)
    total_services = services_result.fetchone().count
    
    # Get 24h stats
    logs_query = text("""
        SELECT 
            COUNT(*) as total_logs,
            COUNT(*) FILTER (WHERE level IN ('ERROR', 'CRITICAL')) as error_count
        FROM log_entries
        WHERE timestamp >= :since
    """)
    logs_result = await db.execute(logs_query, {"since": last_24h})
    logs_row = logs_result.fetchone()
    
    # Get anomaly count
    anomaly_query = text("""
        SELECT 
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE status IN ('open', 'acknowledged')) as active
        FROM anomalies
        WHERE timestamp >= :since
    """)
    anomaly_result = await db.execute(anomaly_query, {"since": last_24h})
    anomaly_row = anomaly_result.fetchone()
    
    # Get alert count
    alert_query = text("""
        SELECT COUNT(*) as total
        FROM alerts
        WHERE timestamp >= :since
    """)
    alert_result = await db.execute(alert_query, {"since": last_24h})
    alert_row = alert_result.fetchone()
    
    # Calculate log rate (last hour)
    rate_query = text("""
        SELECT COUNT(*) as count
        FROM log_entries
        WHERE timestamp >= :since
    """)
    rate_result = await db.execute(rate_query, {"since": last_hour})
    rate_row = rate_result.fetchone()
    log_rate = rate_row.count / 3600  # logs per second
    
    # Get services with active anomalies
    affected_query = text("""
        SELECT DISTINCT service_name
        FROM anomalies
        WHERE status IN ('open', 'acknowledged')
        AND timestamp >= :since
    """)
    affected_result = await db.execute(affected_query, {"since": last_24h})
    affected_services = [r.service_name for r in affected_result.fetchall()]
    
    return {
        "total_services": total_services,
        "total_logs_24h": logs_row.total_logs,
        "error_count_24h": logs_row.error_count,
        "total_anomalies_24h": anomaly_row.total,
        "active_anomalies": anomaly_row.active,
        "total_alerts_24h": alert_row.total,
        "log_rate_per_second": round(log_rate, 2),
        "services_with_anomalies": affected_services,
        "timestamp": now.isoformat()
    }


@router.get("/logs/volume")
async def get_log_volume(
    interval: str = Query("1m", regex="^(1m|5m|15m|1h|6h|1d)$"),
    hours: int = Query(24, ge=1, le=168),
    service_name: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Get log volume time series data.
    """
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    
    # Map interval to PostgreSQL interval
    interval_map = {
        "1m": "1 minute",
        "5m": "5 minutes",
        "15m": "15 minutes",
        "1h": "1 hour",
        "6h": "6 hours",
        "1d": "1 day"
    }
    pg_interval = interval_map[interval]
    
    conditions = ["timestamp >= :since"]
    params = {"since": since}
    
    if service_name:
        conditions.append("service_name = :service_name")
        params["service_name"] = service_name
    
    where_clause = " AND ".join(conditions)
    
    query = text(f"""
        SELECT 
            time_bucket('{pg_interval}', timestamp) as bucket,
            level,
            COUNT(*) as count
        FROM log_entries
        WHERE {where_clause}
        GROUP BY bucket, level
        ORDER BY bucket
    """)
    
    result = await db.execute(query, params)
    rows = result.fetchall()
    
    # Organize by timestamp
    data = {}
    for row in rows:
        ts = row.bucket.isoformat()
        if ts not in data:
            data[ts] = {
                "timestamp": ts,
                "DEBUG": 0,
                "INFO": 0,
                "WARNING": 0,
                "ERROR": 0,
                "CRITICAL": 0,
                "total": 0
            }
        data[ts][row.level] = row.count
        data[ts]["total"] += row.count
    
    return {
        "interval": interval,
        "hours": hours,
        "service_name": service_name,
        "data": list(data.values())
    }


@router.get("/logs/by-service")
async def get_logs_by_service(
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """
    Get log counts grouped by service.
    """
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    
    query = text("""
        SELECT 
            service_name,
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE level = 'ERROR') as errors,
            COUNT(*) FILTER (WHERE level = 'WARNING') as warnings,
            COUNT(*) FILTER (WHERE level = 'CRITICAL') as critical
        FROM log_entries
        WHERE timestamp >= :since
        GROUP BY service_name
        ORDER BY total DESC
    """)
    
    result = await db.execute(query, {"since": since})
    rows = result.fetchall()
    
    return {
        "hours": hours,
        "services": [
            {
                "service_name": row.service_name,
                "total": row.total,
                "errors": row.errors,
                "warnings": row.warnings,
                "critical": row.critical,
                "error_rate": round(row.errors / row.total * 100, 2) if row.total > 0 else 0
            }
            for row in rows
        ]
    }


@router.get("/anomalies/timeline")
async def get_anomaly_timeline(
    interval: str = Query("1h", regex="^(15m|1h|6h|1d)$"),
    hours: int = Query(24, ge=1, le=168),
    service_name: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Get anomaly count time series data.
    """
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    
    interval_map = {
        "15m": "15 minutes",
        "1h": "1 hour",
        "6h": "6 hours",
        "1d": "1 day"
    }
    pg_interval = interval_map[interval]
    
    conditions = ["timestamp >= :since"]
    params = {"since": since}
    
    if service_name:
        conditions.append("service_name = :service_name")
        params["service_name"] = service_name
    
    where_clause = " AND ".join(conditions)
    
    query = text(f"""
        SELECT 
            time_bucket('{pg_interval}', timestamp) as bucket,
            severity,
            COUNT(*) as count,
            AVG(anomaly_score) as avg_score
        FROM anomalies
        WHERE {where_clause}
        GROUP BY bucket, severity
        ORDER BY bucket
    """)
    
    result = await db.execute(query, params)
    rows = result.fetchall()
    
    # Organize by timestamp
    data = {}
    for row in rows:
        ts = row.bucket.isoformat()
        if ts not in data:
            data[ts] = {
                "timestamp": ts,
                "low": 0,
                "medium": 0,
                "high": 0,
                "critical": 0,
                "total": 0,
                "avg_score": 0
            }
        data[ts][row.severity] = row.count
        data[ts]["total"] += row.count
        data[ts]["avg_score"] = round(row.avg_score, 3)
    
    return {
        "interval": interval,
        "hours": hours,
        "service_name": service_name,
        "data": list(data.values())
    }


@router.get("/health")
async def get_service_health(
    db: AsyncSession = Depends(get_db)
):
    """
    Get health status for all services.
    """
    last_hour = datetime.now(timezone.utc) - timedelta(hours=1)
    
    query = text("""
        WITH service_stats AS (
            SELECT 
                s.name as service_name,
                COUNT(l.id) as log_count,
                COUNT(l.id) FILTER (WHERE l.level IN ('ERROR', 'CRITICAL')) as error_count,
                MAX(l.timestamp) as last_log
            FROM services s
            LEFT JOIN log_entries l ON s.name = l.service_name AND l.timestamp >= :since
            GROUP BY s.name
        ),
        anomaly_stats AS (
            SELECT 
                service_name,
                COUNT(*) as anomaly_count,
                MAX(anomaly_score) as max_score
            FROM anomalies
            WHERE timestamp >= :since AND status IN ('open', 'acknowledged')
            GROUP BY service_name
        )
        SELECT 
            ss.service_name,
            ss.log_count,
            ss.error_count,
            ss.last_log,
            COALESCE(ast.anomaly_count, 0) as anomaly_count,
            COALESCE(ast.max_score, 0) as max_score
        FROM service_stats ss
        LEFT JOIN anomaly_stats ast ON ss.service_name = ast.service_name
        ORDER BY ast.anomaly_count DESC NULLS LAST, ss.error_count DESC
    """)
    
    result = await db.execute(query, {"since": last_hour})
    rows = result.fetchall()
    
    services = []
    for row in rows:
        error_rate = row.error_count / row.log_count * 100 if row.log_count > 0 else 0
        
        # Determine health status
        if row.anomaly_count > 0 and row.max_score > 0.8:
            status = "critical"
        elif row.anomaly_count > 0 or error_rate > 10:
            status = "warning"
        elif row.log_count == 0:
            status = "unknown"
        else:
            status = "healthy"
        
        services.append({
            "service_name": row.service_name,
            "status": status,
            "log_count": row.log_count,
            "error_count": row.error_count,
            "error_rate": round(error_rate, 2),
            "anomaly_count": row.anomaly_count,
            "max_anomaly_score": round(row.max_score, 3),
            "last_log": row.last_log.isoformat() if row.last_log else None
        })
    
    return {"services": services}
