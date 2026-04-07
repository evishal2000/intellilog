"""
IntelliLog Services API
REST endpoints for service management
"""

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from database import get_db
from models.schemas import (
    ServiceCreate,
    ServiceResponse,
    ServiceUpdate,
)

logger = structlog.get_logger(__name__)
router = APIRouter()


@router.get("/", response_model=List[ServiceResponse])
async def get_services(
    db: AsyncSession = Depends(get_db)
):
    """
    Get all registered services.
    """
    query = text("""
        SELECT id, name, description, alert_email, created_at, updated_at
        FROM services
        ORDER BY name
    """)
    
    result = await db.execute(query)
    rows = result.fetchall()
    
    return [
        ServiceResponse(
            id=row.id,
            name=row.name,
            description=row.description,
            alert_email=row.alert_email,
            created_at=row.created_at,
            updated_at=row.updated_at
        )
        for row in rows
    ]


@router.post("/", response_model=ServiceResponse, status_code=201)
async def create_service(
    service: ServiceCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Register a new service.
    """
    # Check if service already exists
    check_query = text("SELECT id FROM services WHERE name = :name")
    check_result = await db.execute(check_query, {"name": service.name})
    if check_result.fetchone():
        raise HTTPException(status_code=400, detail="Service already exists")
    
    query = text("""
        INSERT INTO services (name, description, alert_email)
        VALUES (:name, :description, :alert_email)
        RETURNING id, name, description, alert_email, created_at, updated_at
    """)
    
    result = await db.execute(query, {
        "name": service.name,
        "description": service.description,
        "alert_email": service.alert_email
    })
    
    row = result.fetchone()
    await db.commit()
    
    logger.info("service_created", name=service.name)
    
    return ServiceResponse(
        id=row.id,
        name=row.name,
        description=row.description,
        alert_email=row.alert_email,
        created_at=row.created_at,
        updated_at=row.updated_at
    )


@router.get("/{service_name}", response_model=ServiceResponse)
async def get_service(
    service_name: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Get a specific service by name.
    """
    query = text("""
        SELECT id, name, description, alert_email, created_at, updated_at
        FROM services
        WHERE name = :name
    """)
    
    result = await db.execute(query, {"name": service_name})
    row = result.fetchone()
    
    if not row:
        raise HTTPException(status_code=404, detail="Service not found")
    
    return ServiceResponse(
        id=row.id,
        name=row.name,
        description=row.description,
        alert_email=row.alert_email,
        created_at=row.created_at,
        updated_at=row.updated_at
    )


@router.patch("/{service_name}", response_model=ServiceResponse)
async def update_service(
    service_name: str,
    update: ServiceUpdate,
    db: AsyncSession = Depends(get_db)
):
    """
    Update a service's details.
    """
    updates = []
    params = {"name": service_name}
    
    if update.description is not None:
        updates.append("description = :description")
        params["description"] = update.description
    
    if update.alert_email is not None:
        updates.append("alert_email = :alert_email")
        params["alert_email"] = update.alert_email
    
    if not updates:
        raise HTTPException(status_code=400, detail="No updates provided")
    
    set_clause = ", ".join(updates)
    
    query = text(f"""
        UPDATE services
        SET {set_clause}
        WHERE name = :name
        RETURNING id, name, description, alert_email, created_at, updated_at
    """)
    
    result = await db.execute(query, params)
    row = result.fetchone()
    await db.commit()
    
    if not row:
        raise HTTPException(status_code=404, detail="Service not found")
    
    logger.info("service_updated", name=service_name)
    
    return ServiceResponse(
        id=row.id,
        name=row.name,
        description=row.description,
        alert_email=row.alert_email,
        created_at=row.created_at,
        updated_at=row.updated_at
    )


@router.delete("/{service_name}", status_code=204)
async def delete_service(
    service_name: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Delete a service.
    """
    query = text("DELETE FROM services WHERE name = :name RETURNING id")
    result = await db.execute(query, {"name": service_name})
    row = result.fetchone()
    await db.commit()
    
    if not row:
        raise HTTPException(status_code=404, detail="Service not found")
    
    logger.info("service_deleted", name=service_name)


@router.get("/{service_name}/stats")
async def get_service_stats(
    service_name: str,
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """
    Get detailed statistics for a specific service.
    """
    from datetime import timedelta
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    
    # Check service exists
    check_query = text("SELECT id FROM services WHERE name = :name")
    check_result = await db.execute(check_query, {"name": service_name})
    if not check_result.fetchone():
        raise HTTPException(status_code=404, detail="Service not found")
    
    # Get log stats
    log_query = text("""
        SELECT 
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE level = 'DEBUG') as debug_count,
            COUNT(*) FILTER (WHERE level = 'INFO') as info_count,
            COUNT(*) FILTER (WHERE level = 'WARNING') as warning_count,
            COUNT(*) FILTER (WHERE level = 'ERROR') as error_count,
            COUNT(*) FILTER (WHERE level = 'CRITICAL') as critical_count,
            MIN(timestamp) as first_log,
            MAX(timestamp) as last_log
        FROM log_entries
        WHERE service_name = :service_name AND timestamp >= :since
    """)
    
    log_result = await db.execute(log_query, {"service_name": service_name, "since": since})
    log_row = log_result.fetchone()
    
    # Get anomaly stats
    anomaly_query = text("""
        SELECT 
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE status = 'open') as open_count,
            AVG(anomaly_score) as avg_score,
            MAX(anomaly_score) as max_score
        FROM anomalies
        WHERE service_name = :service_name AND timestamp >= :since
    """)
    
    anomaly_result = await db.execute(anomaly_query, {"service_name": service_name, "since": since})
    anomaly_row = anomaly_result.fetchone()
    
    # Get alert stats
    alert_query = text("""
        SELECT 
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE status = 'sent') as sent_count
        FROM alerts
        WHERE service_name = :service_name AND timestamp >= :since
    """)
    
    alert_result = await db.execute(alert_query, {"service_name": service_name, "since": since})
    alert_row = alert_result.fetchone()
    
    return {
        "service_name": service_name,
        "period_hours": hours,
        "logs": {
            "total": log_row.total,
            "by_level": {
                "debug": log_row.debug_count,
                "info": log_row.info_count,
                "warning": log_row.warning_count,
                "error": log_row.error_count,
                "critical": log_row.critical_count
            },
            "error_rate": round((log_row.error_count + log_row.critical_count) / log_row.total * 100, 2) if log_row.total > 0 else 0,
            "first_log": log_row.first_log.isoformat() if log_row.first_log else None,
            "last_log": log_row.last_log.isoformat() if log_row.last_log else None
        },
        "anomalies": {
            "total": anomaly_row.total,
            "open": anomaly_row.open_count,
            "avg_score": round(anomaly_row.avg_score or 0, 3),
            "max_score": round(anomaly_row.max_score or 0, 3)
        },
        "alerts": {
            "total": alert_row.total,
            "sent": alert_row.sent_count
        }
    }
