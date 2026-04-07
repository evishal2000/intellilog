"""
IntelliLog - Real-Time Log Intelligence Platform
Main FastAPI Application
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import structlog

from config import settings
from database import init_db, close_db
from api import logs, anomalies, alerts, metrics, services
from services.kafka_producer import KafkaProducerService

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan manager."""
    logger.info("Starting IntelliLog API server...")
    
    # Initialize database
    await init_db()
    logger.info("Database initialized")
    
    # Initialize Kafka producer
    app.state.kafka_producer = KafkaProducerService()
    await app.state.kafka_producer.start()
    logger.info("Kafka producer initialized")
    
    yield
    
    # Cleanup
    logger.info("Shutting down IntelliLog API server...")
    await app.state.kafka_producer.stop()
    await close_db()
    logger.info("Shutdown complete")


# Create FastAPI application
app = FastAPI(
    title="IntelliLog API",
    description="Real-Time Log Intelligence Platform API",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = datetime.now(timezone.utc)
    
    response = await call_next(request)
    
    duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
    
    logger.info(
        "request_completed",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=round(duration_ms, 2)
    )
    
    return response


# Exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("unhandled_exception", error=str(exc))
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error": str(exc)}
    )


# Health check endpoint
@app.get("/health", tags=["System"])
async def health_check():
    """Health check endpoint for container orchestration."""
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "1.0.0"
    }


# Readiness check
@app.get("/ready", tags=["System"])
async def readiness_check():
    """Readiness check for Kubernetes-style deployments."""
    # TODO: Add actual checks for Kafka, DB, Redis
    return {
        "status": "ready",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": {
            "database": "ok",
            "kafka": "ok",
            "redis": "ok"
        }
    }


# Include routers
app.include_router(logs.router, prefix="/api/logs", tags=["Logs"])
app.include_router(anomalies.router, prefix="/api/anomalies", tags=["Anomalies"])
app.include_router(alerts.router, prefix="/api/alerts", tags=["Alerts"])
app.include_router(metrics.router, prefix="/api/metrics", tags=["Metrics"])
app.include_router(services.router, prefix="/api/services", tags=["Services"])


@app.get("/", tags=["System"])
async def root():
    """API root endpoint."""
    return {
        "name": "IntelliLog API",
        "version": "1.0.0",
        "description": "Real-Time Log Intelligence Platform",
        "docs": "/docs",
        "health": "/health"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
