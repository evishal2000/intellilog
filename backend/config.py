"""
IntelliLog Configuration
Environment-based settings using Pydantic
"""

from functools import lru_cache
from typing import List, Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Application
    app_name: str = "IntelliLog"
    debug: bool = False
    environment: str = "development"
    
    # Kafka
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_consumer_group: str = "intellilog-consumers"
    kafka_raw_topic: str = "logs.raw"
    kafka_processed_topic: str = "logs.processed"
    kafka_anomaly_topic: str = "anomalies.detected"
    kafka_alert_topic: str = "alerts.outbound"
    
    # Database
    database_url: str = "postgresql://intellilog:intellilog@localhost:5432/intellilog"
    database_pool_size: int = 10
    database_max_overflow: int = 20
    
    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_prefix: str = "intellilog:"
    
    # Anomaly Detection
    anomaly_threshold: float = 0.7
    anomaly_window_size: int = 100
    model_retrain_interval: int = 3600  # seconds
    model_path: str = "/app/models/isolation_forest.joblib"
    
    # Alerting
    alert_cooldown_seconds: int = 300
    alert_dedup_window: int = 600
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_use_tls: bool = False
    alert_from_email: str = "alerts@intellilog.local"
    
    # Feature Flags
    enable_ml_inference: bool = True
    enable_alerting: bool = True
    enable_metrics_aggregation: bool = True
    
    # Sliding Window Buffer
    buffer_max_size: int = 1000
    buffer_flush_interval: float = 1.0  # seconds
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
