"""
IntelliLog Kafka Producer Service
Async Kafka producer for publishing log events
"""

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from aiokafka import AIOKafkaProducer
import structlog

from config import settings

logger = structlog.get_logger(__name__)


class KafkaProducerService:
    """Async Kafka producer for publishing events."""
    
    def __init__(self):
        self._producer: Optional[AIOKafkaProducer] = None
        self._started = False
    
    async def start(self) -> None:
        """Start the Kafka producer."""
        if self._started:
            return
        
        self._producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=lambda v: json.dumps(v, default=str).encode('utf-8'),
            key_serializer=lambda k: k.encode('utf-8') if k else None,
            acks='all',
            compression_type='gzip',
            max_batch_size=32768,
            linger_ms=10,
        )
        
        await self._producer.start()
        self._started = True
        logger.info("Kafka producer started", servers=settings.kafka_bootstrap_servers)
    
    async def stop(self) -> None:
        """Stop the Kafka producer."""
        if self._producer and self._started:
            await self._producer.stop()
            self._started = False
            logger.info("Kafka producer stopped")
    
    async def send_log(self, log_data: Dict[str, Any]) -> None:
        """
        Send a log entry to the raw logs topic.
        
        Args:
            log_data: Log entry data dictionary
        """
        if not self._started:
            raise RuntimeError("Kafka producer not started")
        
        # Use service_name as partition key for ordering
        key = log_data.get("service_name", "unknown")
        
        # Add ingestion timestamp
        log_data["ingested_at"] = datetime.now(timezone.utc).isoformat()
        
        await self._producer.send_and_wait(
            topic=settings.kafka_raw_topic,
            value=log_data,
            key=key
        )
        
        logger.debug(
            "log_published",
            topic=settings.kafka_raw_topic,
            service=key
        )
    
    async def send_batch(self, logs: list[Dict[str, Any]]) -> int:
        """
        Send a batch of log entries.
        
        Args:
            logs: List of log entry dictionaries
            
        Returns:
            Number of logs sent
        """
        if not self._started:
            raise RuntimeError("Kafka producer not started")
        
        ingested_at = datetime.now(timezone.utc).isoformat()
        
        tasks = []
        for log_data in logs:
            log_data["ingested_at"] = ingested_at
            key = log_data.get("service_name", "unknown")
            
            task = self._producer.send(
                topic=settings.kafka_raw_topic,
                value=log_data,
                key=key
            )
            tasks.append(task)
        
        # Wait for all sends to complete
        await asyncio.gather(*tasks)
        await self._producer.flush()
        
        logger.info("batch_published", count=len(logs), topic=settings.kafka_raw_topic)
        return len(logs)
    
    async def send_anomaly(self, anomaly_data: Dict[str, Any]) -> None:
        """
        Send an anomaly event to the anomalies topic.
        
        Args:
            anomaly_data: Anomaly data dictionary
        """
        if not self._started:
            raise RuntimeError("Kafka producer not started")
        
        key = anomaly_data.get("service_name", "unknown")
        
        await self._producer.send_and_wait(
            topic=settings.kafka_anomaly_topic,
            value=anomaly_data,
            key=key
        )
        
        logger.info(
            "anomaly_published",
            topic=settings.kafka_anomaly_topic,
            service=key,
            score=anomaly_data.get("anomaly_score")
        )
    
    async def send_alert(self, alert_data: Dict[str, Any]) -> None:
        """
        Send an alert event to the alerts topic.
        
        Args:
            alert_data: Alert data dictionary
        """
        if not self._started:
            raise RuntimeError("Kafka producer not started")
        
        key = alert_data.get("service_name", "unknown")
        
        await self._producer.send_and_wait(
            topic=settings.kafka_alert_topic,
            value=alert_data,
            key=key
        )
        
        logger.info(
            "alert_published",
            topic=settings.kafka_alert_topic,
            service=key,
            recipient=alert_data.get("recipient")
        )
