"""
IntelliLog Anomaly Detector Consumer
Kafka consumer for real-time anomaly detection with deduplication
"""

import asyncio
import json
import signal
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
import asyncpg
import redis.asyncio as redis
import structlog

from config import settings
from ml.anomaly_detector import AnomalyDetector

logger = structlog.get_logger(__name__)


class DeduplicationService:
    """
    Per-service deduplication with cooldown logic.
    
    Prevents alert noise by suppressing duplicate anomalies
    within a configurable time window.
    """
    
    def __init__(self, redis_client: redis.Redis, cooldown_seconds: int = 300):
        self.redis = redis_client
        self.cooldown = cooldown_seconds
        self.prefix = f"{settings.redis_prefix}anomaly:dedup:"
    
    async def should_alert(self, service_name: str, anomaly_hash: str) -> bool:
        """
        Check if we should send an alert for this anomaly.
        
        Returns True if this is a new anomaly or cooldown has passed.
        """
        key = f"{self.prefix}{service_name}:{anomaly_hash}"
        
        # Check if key exists
        exists = await self.redis.exists(key)
        
        if exists:
            logger.debug(
                "anomaly_deduplicated",
                service=service_name,
                hash=anomaly_hash
            )
            return False
        
        # Set key with expiry
        await self.redis.setex(key, self.cooldown, "1")
        return True
    
    async def get_last_anomaly(self, service_name: str) -> Optional[Dict[str, Any]]:
        """Get the last anomaly for a service."""
        key = f"{settings.redis_prefix}anomaly:last:{service_name}"
        data = await self.redis.get(key)
        if data:
            return json.loads(data)
        return None
    
    async def set_last_anomaly(self, service_name: str, anomaly: Dict[str, Any]) -> None:
        """Store the last anomaly for a service."""
        key = f"{settings.redis_prefix}anomaly:last:{service_name}"
        await self.redis.setex(key, 3600, json.dumps(anomaly, default=str))
    
    def compute_hash(self, features: Dict[str, Any]) -> str:
        """
        Compute a hash for anomaly deduplication.
        
        Similar anomalies (same severity, similar features) get the same hash.
        """
        import hashlib
        
        # Round features for similarity matching
        rounded = {
            "error_rate": round(features.get("error_rate", 0), 1),
            "log_rate": round(features.get("log_rate", 0) / 10) * 10,
            "entropy": round(features.get("message_entropy", 0), 0)
        }
        
        hash_input = json.dumps(rounded, sort_keys=True)
        return hashlib.md5(hash_input.encode()).hexdigest()[:12]


class AnomalyDetectorConsumer:
    """
    Kafka consumer that runs anomaly detection on processed log batches.
    
    Features:
    - Real-time ML inference
    - Per-service deduplication
    - Cooldown-based alert suppression
    - Automatic model retraining
    """
    
    def __init__(self):
        self.consumer: Optional[AIOKafkaConsumer] = None
        self.producer: Optional[AIOKafkaProducer] = None
        self.db_pool: Optional[asyncpg.Pool] = None
        self.redis_client: Optional[redis.Redis] = None
        self.detector = AnomalyDetector()
        self.dedup: Optional[DeduplicationService] = None
        self._running = False
    
    async def start(self) -> None:
        """Start the anomaly detector."""
        logger.info("Starting anomaly detector...")
        
        # Create database pool
        self.db_pool = await asyncpg.create_pool(
            settings.database_url,
            min_size=5,
            max_size=20
        )
        
        # Create Redis client
        self.redis_client = redis.from_url(settings.redis_url)
        self.dedup = DeduplicationService(
            self.redis_client,
            cooldown_seconds=settings.alert_dedup_window
        )
        
        # Create Kafka consumer
        self.consumer = AIOKafkaConsumer(
            settings.kafka_processed_topic,
            bootstrap_servers=settings.kafka_bootstrap_servers,
            group_id=f"{settings.kafka_consumer_group}-anomaly",
            auto_offset_reset="latest",
            enable_auto_commit=True,
            value_deserializer=lambda m: json.loads(m.decode('utf-8'))
        )
        await self.consumer.start()
        logger.info("Kafka consumer started", topic=settings.kafka_processed_topic)
        
        # Create Kafka producer for alerts
        self.producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=lambda v: json.dumps(v, default=str).encode('utf-8'),
            key_serializer=lambda k: k.encode('utf-8') if k else None,
            acks='all'
        )
        await self.producer.start()
        
        self._running = True
        logger.info("Anomaly detector started")
    
    async def stop(self) -> None:
        """Stop the anomaly detector."""
        logger.info("Stopping anomaly detector...")
        self._running = False
        
        if self.consumer:
            await self.consumer.stop()
        
        if self.producer:
            await self.producer.stop()
        
        if self.redis_client:
            await self.redis_client.close()
        
        if self.db_pool:
            await self.db_pool.close()
        
        logger.info("Anomaly detector stopped")
    
    async def _store_anomaly(
        self,
        service_name: str,
        result: Dict[str, Any],
        log_ids: list
    ) -> int:
        """Store detected anomaly in database."""
        async with self.db_pool.acquire() as conn:
            anomaly_id = await conn.fetchval(
                """
                INSERT INTO anomalies 
                    (timestamp, service_name, anomaly_score, severity, 
                     log_entry_ids, features, root_cause_summary)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                RETURNING id
                """,
                datetime.now(timezone.utc),
                service_name,
                result["anomaly_score"],
                result["severity"],
                log_ids,
                json.dumps(result["features"]),
                "; ".join(result["contributing_factors"])
            )
            return anomaly_id
    
    async def _get_service_alert_email(self, service_name: str) -> Optional[str]:
        """Get alert email for a service."""
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT alert_email FROM services WHERE name = $1",
                service_name
            )
            return row["alert_email"] if row else None
    
    async def _publish_alert(
        self,
        anomaly_id: int,
        service_name: str,
        result: Dict[str, Any],
        recipient: str
    ) -> None:
        """Publish alert to the alerts topic."""
        alert_data = {
            "anomaly_id": anomaly_id,
            "service_name": service_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "alert_type": "email",
            "recipient": recipient,
            "severity": result["severity"],
            "anomaly_score": result["anomaly_score"],
            "features": result["features"],
            "contributing_factors": result["contributing_factors"],
            "subject": f"[{result['severity'].upper()}] Anomaly detected in {service_name}",
            "body": self._generate_alert_body(service_name, result)
        }
        
        await self.producer.send_and_wait(
            settings.kafka_alert_topic,
            value=alert_data,
            key=service_name
        )
        
        logger.info(
            "alert_published",
            anomaly_id=anomaly_id,
            service=service_name,
            recipient=recipient
        )
    
    def _generate_alert_body(self, service_name: str, result: Dict[str, Any]) -> str:
        """Generate alert email body."""
        features = result["features"]
        factors = result["contributing_factors"]
        
        return f"""
Anomaly Detected in {service_name}
{'='*50}

Severity: {result['severity'].upper()}
Anomaly Score: {result['anomaly_score']:.2%}
Detected At: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}

Contributing Factors:
{chr(10).join(f'  • {f}' for f in factors)}

Metrics Snapshot:
  • Log Rate: {features['log_rate']:.2f} logs/sec
  • Error Rate: {features['error_rate']*100:.1f}%
  • Message Entropy: {features['message_entropy']:.2f}
  • Unique Messages: {features['unique_messages']}

Action Required:
Please investigate the service logs and metrics immediately.

---
IntelliLog Alert System
        """.strip()
    
    async def _process_batch(self, message_value: Dict[str, Any]) -> None:
        """Process a batch of logs for anomaly detection."""
        service_name = message_value.get("service_name", "unknown")
        logs = message_value.get("logs", [])
        
        if not logs:
            return
        
        try:
            # Run anomaly detection
            result = await self.detector.detect(
                logs=logs,
                service_name=service_name,
                window_seconds=60.0
            )
            
            if not result["is_anomaly"]:
                return
            
            # Check deduplication
            anomaly_hash = self.dedup.compute_hash(result["features"])
            should_alert = await self.dedup.should_alert(service_name, anomaly_hash)
            
            # Store anomaly (even if deduplicated)
            # Get log IDs (we don't have them here, so use empty list)
            anomaly_id = await self._store_anomaly(service_name, result, [])
            
            # Update last anomaly
            await self.dedup.set_last_anomaly(service_name, {
                "anomaly_id": anomaly_id,
                "score": result["anomaly_score"],
                "severity": result["severity"],
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
            
            # Send alert if not deduplicated
            if should_alert:
                recipient = await self._get_service_alert_email(service_name)
                if recipient:
                    await self._publish_alert(
                        anomaly_id,
                        service_name,
                        result,
                        recipient
                    )
                else:
                    logger.warning(
                        "no_alert_recipient",
                        service=service_name,
                        anomaly_id=anomaly_id
                    )
            else:
                logger.info(
                    "anomaly_stored_deduped",
                    service=service_name,
                    anomaly_id=anomaly_id,
                    score=result["anomaly_score"]
                )
        
        except Exception as e:
            logger.error(
                "anomaly_detection_failed",
                service=service_name,
                error=str(e)
            )
    
    async def run(self) -> None:
        """Main consumer loop."""
        await self.start()
        
        try:
            async for message in self.consumer:
                if not self._running:
                    break
                
                await self._process_batch(message.value)
        
        finally:
            await self.stop()


async def main():
    """Main entry point."""
    consumer = AnomalyDetectorConsumer()
    
    loop = asyncio.get_event_loop()
    
    def signal_handler():
        logger.info("Shutdown signal received")
        asyncio.create_task(consumer.stop())
    
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, signal_handler)
    
    await consumer.run()


if __name__ == "__main__":
    asyncio.run(main())
