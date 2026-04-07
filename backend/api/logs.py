"""
IntelliLog Logs API
REST endpoints for log ingestion and querying
"""

import asyncio
from datetime import datetime, timezone, timedelta
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse
import structlog
import json

from database import get_db
from models.schemas import (
    LogEntryCreate,
    LogEntryResponse,
    LogBatchCreate,
    LogLevel,
)

logger = structlog.get_logger(__name__)
router = APIRouter()


@router.post("/", status_code=201)
async def ingest_log(
    log_entry: LogEntryCreate,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Ingest a single log entry.
    
    The log is published to Kafka for async processing and
    stored directly for immediate querying.
    """
    # Publish to Kafka
    kafka_producer = request.app.state.kafka_producer
    await kafka_producer.send_log(log_entry.model_dump(mode='json'))
    
    # Also store directly for immediate availability
    query = text("""
        INSERT INTO log_entries (timestamp, service_name, level, message, metadata, trace_id, span_id)
        VALUES (:timestamp, :service_name, :level, :message, :metadata, :trace_id, :span_id)
        RETURNING id, timestamp, service_name, level, message, metadata, trace_id, span_id, processed_at
    """)
    
    result = await db.execute(query, {
        "timestamp": log_entry.timestamp or datetime.now(timezone.utc),
        "service_name": log_entry.service_name,
        "level": log_entry.level.value,
        "message": log_entry.message,
        "metadata": json.dumps(log_entry.metadata),
        "trace_id": log_entry.trace_id,
        "span_id": log_entry.span_id,
    })
    
    row = result.fetchone()
    await db.commit()
    
    logger.info("log_ingested", service=log_entry.service_name, level=log_entry.level.value)
    
    return {
        "id": row.id,
        "timestamp": row.timestamp.isoformat(),
        "service_name": row.service_name,
        "level": row.level,
        "message": row.message,
        "status": "ingested"
    }


@router.post("/batch", status_code=201)
async def ingest_batch(
    batch: LogBatchCreate,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Ingest a batch of log entries.
    
    Optimized for high-throughput ingestion with batch Kafka publishing.
    """
    kafka_producer = request.app.state.kafka_producer
    
    # Publish batch to Kafka
    logs_data = [log.model_dump(mode='json') for log in batch.logs]
    count = await kafka_producer.send_batch(logs_data)
    
    # Batch insert to database
    now = datetime.now(timezone.utc)
    values = []
    for log in batch.logs:
        values.append({
            "timestamp": log.timestamp or now,
            "service_name": log.service_name,
            "level": log.level.value,
            "message": log.message,
            "metadata": json.dumps(log.metadata),
            "trace_id": log.trace_id,
            "span_id": log.span_id,
        })
    
    # Use COPY or batch insert
    for val in values:
        query = text("""
            INSERT INTO log_entries (timestamp, service_name, level, message, metadata, trace_id, span_id)
            VALUES (:timestamp, :service_name, :level, :message, :metadata, :trace_id, :span_id)
        """)
        await db.execute(query, val)
    
    await db.commit()
    
    logger.info("batch_ingested", count=count)
    
    return {
        "status": "ingested",
        "count": count,
        "timestamp": now.isoformat()
    }


@router.get("/", response_model=List[LogEntryResponse])
async def get_logs(
    service_name: Optional[str] = Query(None, description="Filter by service name"),
    level: Optional[LogLevel] = Query(None, description="Filter by log level"),
    start_time: Optional[datetime] = Query(None, description="Start of time range"),
    end_time: Optional[datetime] = Query(None, description="End of time range"),
    search: Optional[str] = Query(None, description="Search in message text"),
    trace_id: Optional[str] = Query(None, description="Filter by trace ID"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Result offset"),
    db: AsyncSession = Depends(get_db)
):
    """
    Query log entries with filtering and pagination.
    
    Supports filtering by service, level, time range, and text search.
    """
    # Build dynamic query
    conditions = ["1=1"]
    params = {"limit": limit, "offset": offset}
    
    if service_name:
        conditions.append("service_name = :service_name")
        params["service_name"] = service_name
    
    if level:
        conditions.append("level = :level")
        params["level"] = level.value
    
    if start_time:
        conditions.append("timestamp >= :start_time")
        params["start_time"] = start_time
    
    if end_time:
        conditions.append("timestamp <= :end_time")
        params["end_time"] = end_time
    
    if search:
        conditions.append("message ILIKE :search")
        params["search"] = f"%{search}%"
    
    if trace_id:
        conditions.append("trace_id = :trace_id")
        params["trace_id"] = trace_id
    
    where_clause = " AND ".join(conditions)
    
    query = text(f"""
        SELECT id, timestamp, service_name, level, message, 
               metadata, trace_id, span_id, processed_at
        FROM log_entries
        WHERE {where_clause}
        ORDER BY timestamp DESC
        LIMIT :limit OFFSET :offset
    """)
    
    result = await db.execute(query, params)
    rows = result.fetchall()
    
    return [
        LogEntryResponse(
            id=row.id,
            timestamp=row.timestamp,
            service_name=row.service_name,
            level=LogLevel(row.level),
            message=row.message,
            metadata=json.loads(row.metadata) if isinstance(row.metadata, str) else row.metadata,
            trace_id=row.trace_id,
            span_id=row.span_id,
            processed_at=row.processed_at
        )
        for row in rows
    ]


@router.get("/stream")
async def stream_logs(
    request: Request,
    service_name: Optional[str] = Query(None),
    level: Optional[LogLevel] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Server-Sent Events stream of real-time logs.
    
    Streams new log entries as they are ingested.
    """
    async def event_generator():
        last_id = 0
        
        # Get initial last ID
        result = await db.execute(text("SELECT COALESCE(MAX(id), 0) as max_id FROM log_entries"))
        row = result.fetchone()
        last_id = row.max_id
        
        while True:
            if await request.is_disconnected():
                break
            
            # Build query for new logs
            conditions = ["id > :last_id"]
            params = {"last_id": last_id, "limit": 100}
            
            if service_name:
                conditions.append("service_name = :service_name")
                params["service_name"] = service_name
            
            if level:
                conditions.append("level = :level")
                params["level"] = level.value
            
            where_clause = " AND ".join(conditions)
            
            query = text(f"""
                SELECT id, timestamp, service_name, level, message, 
                       metadata, trace_id, span_id, processed_at
                FROM log_entries
                WHERE {where_clause}
                ORDER BY id ASC
                LIMIT :limit
            """)
            
            result = await db.execute(query, params)
            rows = result.fetchall()
            
            for row in rows:
                log_data = {
                    "id": row.id,
                    "timestamp": row.timestamp.isoformat(),
                    "service_name": row.service_name,
                    "level": row.level,
                    "message": row.message,
                    "metadata": json.loads(row.metadata) if isinstance(row.metadata, str) else row.metadata,
                    "trace_id": row.trace_id,
                    "span_id": row.span_id,
                }
                last_id = row.id
                yield {
                    "event": "log",
                    "id": str(row.id),
                    "data": json.dumps(log_data)
                }
            
            await asyncio.sleep(1)  # Poll interval
    
    return EventSourceResponse(event_generator())


@router.get("/count")
async def get_log_count(
    service_name: Optional[str] = Query(None),
    level: Optional[LogLevel] = Query(None),
    start_time: Optional[datetime] = Query(None),
    end_time: Optional[datetime] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get count of log entries matching filters."""
    conditions = ["1=1"]
    params = {}
    
    if service_name:
        conditions.append("service_name = :service_name")
        params["service_name"] = service_name
    
    if level:
        conditions.append("level = :level")
        params["level"] = level.value
    
    if start_time:
        conditions.append("timestamp >= :start_time")
        params["start_time"] = start_time
    
    if end_time:
        conditions.append("timestamp <= :end_time")
        params["end_time"] = end_time
    
    where_clause = " AND ".join(conditions)
    
    query = text(f"SELECT COUNT(*) as count FROM log_entries WHERE {where_clause}")
    result = await db.execute(query, params)
    row = result.fetchone()
    
    return {"count": row.count}


@router.get("/{log_id}", response_model=LogEntryResponse)
async def get_log_by_id(
    log_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Get a specific log entry by ID."""
    query = text("""
        SELECT id, timestamp, service_name, level, message, 
               metadata, trace_id, span_id, processed_at
        FROM log_entries
        WHERE id = :log_id
    """)
    
    result = await db.execute(query, {"log_id": log_id})
    row = result.fetchone()
    
    if not row:
        raise HTTPException(status_code=404, detail="Log entry not found")
    
    return LogEntryResponse(
        id=row.id,
        timestamp=row.timestamp,
        service_name=row.service_name,
        level=LogLevel(row.level),
        message=row.message,
        metadata=json.loads(row.metadata) if isinstance(row.metadata, str) else row.metadata,
        trace_id=row.trace_id,
        span_id=row.span_id,
        processed_at=row.processed_at
    )
