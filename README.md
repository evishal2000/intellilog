# IntelliLog — Real-Time Log Intelligence Platform

A distributed, event-driven log analytics platform with real-time anomaly detection, automated alerting, and interactive visualization.

## Architecture Overview

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Log Sources   │───▶│  Apache Kafka   │───▶│  Log Processor  │
│  (Applications) │    │  (KRaft Mode)   │    │   (Consumer)    │
└─────────────────┘    └─────────────────┘    └────────┬────────┘
                                                       │
                       ┌───────────────────────────────┼───────────────────────────────┐
                       │                               │                               │
                       ▼                               ▼                               ▼
              ┌─────────────────┐           ┌─────────────────┐           ┌─────────────────┐
              │ Anomaly Engine  │           │   TimescaleDB   │           │  Alert Service  │
              │(Isolation Forest)│           │   (Storage)     │           │    (Email)      │
              └────────┬────────┘           └─────────────────┘           └─────────────────┘
                       │
                       ▼
              ┌─────────────────┐           ┌─────────────────┐
              │   FastAPI       │◀──────────│ React Dashboard │
              │   REST API      │           │  (Visualization) │
              └─────────────────┘           └─────────────────┘
```

## Features

- **High-Throughput Ingestion**: Apache Kafka in KRaft mode for distributed log streaming
- **Real-Time Anomaly Detection**: Isolation Forest ML model for detecting anomalies
- **Smart Alerting**: Per-service deduplication with configurable cooldown periods
- **Email Notifications**: Automated alerts with root cause summaries
- **Interactive Dashboard**: Real-time visualization of log trends and incidents
- **Fully Containerized**: Docker Compose for consistent deployment

## Tech Stack

- **Message Queue**: Apache Kafka 3.6+ (KRaft mode, no ZooKeeper)
- **Backend API**: FastAPI (Python 3.11+)
- **ML Pipeline**: scikit-learn (Isolation Forest)
- **Database**: PostgreSQL with TimescaleDB extension
- **Frontend**: React 18 + Vite + Recharts
- **Containerization**: Docker & Docker Compose

## Quick Start

```bash
# Clone and start all services
docker-compose up --build

# Access the dashboard
open http://localhost:3000

# API documentation
open http://localhost:8000/docs
```

## Project Structure

```
intellilog/
├── docker-compose.yml          # Full stack orchestration
├── kafka/                      # Kafka configuration
├── backend/                    # FastAPI application
│   ├── api/                    # REST endpoints
│   ├── consumers/              # Kafka consumers
│   ├── models/                 # Data models
│   ├── services/               # Business logic
│   └── ml/                     # Anomaly detection
├── alerting/                   # Email notification service
├── frontend/                   # React dashboard
└── scripts/                    # Utility scripts
```

## Configuration

Environment variables are configured in `.env`:

```bash
# Kafka
KAFKA_BOOTSTRAP_SERVERS=kafka:9092

# Database
DATABASE_URL=postgresql://intellilog:intellilog@db:5432/intellilog

# Alerting
SMTP_HOST=mailhog
SMTP_PORT=1025
ALERT_COOLDOWN_SECONDS=300

# ML
ANOMALY_THRESHOLD=0.7
MODEL_RETRAIN_INTERVAL=3600
```

## API Endpoints

| Endpoint              | Method | Description             |
| --------------------- | ------ | ----------------------- |
| `/api/logs`           | POST   | Ingest log entries      |
| `/api/logs/stream`    | GET    | SSE stream of logs      |
| `/api/anomalies`      | GET    | List detected anomalies |
| `/api/anomalies/{id}` | GET    | Anomaly details         |
| `/api/alerts`         | GET    | Alert history           |
| `/api/metrics`        | GET    | System metrics          |
| `/api/services`       | GET    | Registered services     |
