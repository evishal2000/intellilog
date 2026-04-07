"""
IntelliLog Log Processor
Kafka consumer for processing raw log streams with sliding window buffering
"""

import asyncio
import json
import signal
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
import asyncpg
import structlog

from config import settings

logger = structlog.get_logger(__name__)


class SlidingWindowBuffer:
    """
    Sliding window buffer for log ordering guarantees.
    
    Buffers logs per service and flushes them in order
    after a configurable delay.
    """
    
    def __init__(
        self,
        max_size: int = 1000,
        flush_interval: float = 1.0
    ):
        self.max_size = max_size
        self.flush_interval = flush_interval
        self.buffers: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self._lock = asyncio.Lock()
    
    async def add(self, service_name: str, log_entry: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
        """
        Add a log entry to the buffer.
        
        Returns flushed logs if buffer exceeds max size.
        """
        async with self._lock:
            self.buffers[service_name].append(log_entry)
            
            # Force flush if buffer too large
            if len(self.buffers[service_name]) >= self.max_size:
                return await self._flush_service(service_name)
            
            return None
    
    async def _flush_service(self, service_name: str) -> List[Dict[str, Any]]:
        """Flush and return logs for a service."""
        logs = self.buffers[service_name]
        self.buffers[service_name] = []
        
        # Sort by timestamp for ordering guarantee
        logs.sort(key=lambda x: x.get("timestamp", ""))
        
        return logs
    
    async def flush_all(self) -> Dict[str, List[Dict[str, Any]]]:
        """Flush all service buffers."""
        async with self._lock:
            result = {}
            for service_name in list(self.buffers.keys()):
                if self.buffers[service_name]:
                    result[service_name] = await self._flush_service(service_name)
            return result
    
    def get_stats(self) -> Dict[str, int]:
        """Get buffer statistics."""
        return {
            service: len(logs)
            for service, logs in self.buffers.items()
        }


class LogProcessor:
    """
    Kafka consumer that processes raw logs and publishes processed logs.
    
    Features:
    - Sliding window buffering for ordering
    - Batch database insertion
    - Forwards to anomaly detection pipeline
    """
    
    def __init__(self):
        self.consumer: Optional[AIOKafkaConsumer] = None
        self.producer: Optional[AIOKafkaProducer] = None
        self.db_pool: Optional[asyncpg.Pool] = None
        self.buffer = SlidingWindowBuffer(
            max_size=settings.buffer_max_size,
            flush_interval=settings.buffer_flush_interval
        )
        self._running = False
        self._flush_task: Optional[asyncio.Task] = None
    
    async def start(self) -> None:
        """Start the log processor."""
        logger.info("Starting log processor...")
        
        # Create database pool
        self.db_pool = await asyncpg.create_pool(
            settings.database_url,
            min_size=5,
            max_size=20
        )
        logger.info("Database pool created")
        
        # Create Kafka consumer
        self.consumer = AIOKafkaConsumer(
            settings.kafka_raw_topic,
            bootstrap_servers=settings.kafka_bootstrap_servers,
            group_id=f"{settings.kafka_consumer_group}-processor",
            auto_offset_reset="latest",
            enable_auto_commit=True,
            value_deserializer=lambda m: json.loads(m.decode('utf-8'))
        )
        await self.consumer.start()
        logger.info("Kafka consumer started", topic=settings.kafka_raw_topic)
        
        # Create Kafka producer for forwarding
        self.producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=lambda v: json.dumps(v, default=str).encode('utf-8'),
            key_serializer=lambda k: k.encode('utf-8') if k else None,
            acks='all'
        )
        await self.producer.start()
        logger.info("Kafka producer started")
        
        self._running = True
        
        # Start periodic flush task
        self._flush_task = asyncio.create_task(self._periodic_flush())
    
    async def stop(self) -> None:
        """Stop the log processor."""
        logger.info("Stopping log processor...")
        self._running = False
        
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass
        
        # Final flush
        await self._flush_buffers()
        
        if self.consumer:
            await self.consumer.stop()
        
        if self.producer:
            await self.producer.stop()
        
        if self.db_pool:
            await self.db_pool.close()
        
        logger.info("Log processor stopped")
    
    async def _periodic_flush(self) -> None:
        """Periodically flush buffers."""
        while self._running:
            await asyncio.sleep(self.buffer.flush_interval)
            await self._flush_buffers()
    
    async def _flush_buffers(self) -> None:
        """Flush all buffers and process logs."""
        all_logs = await self.buffer.flush_all()
        
        for service_name, logs in all_logs.items():
            if logs:
                await self._process_batch(service_name, logs)
    
    async def _process_batch(
        self,
        service_name: str,
        logs: List[Dict[str, Any]]
    ) -> None:
        """
        Process a batch of logs for a service.
        
        - Insert into database
        - Forward to processed topic
        """
        if not logs:
            return
        
        try:
            # Batch insert to database
            async with self.db_pool.acquire() as conn:
                await conn.executemany(
                    """
                    INSERT INTO log_entries 
                        (timestamp, service_name, level, message, metadata, trace_id, span_id)
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                    ON CONFLICT DO NOTHING
                    """,
                    [
                        (
                            datetime.fromisoformat(log.get("timestamp", datetime.now(timezone.utc).isoformat()).replace("Z", "+00:00")),
                            log.get("service_name", service_name),
                            log.get("level", "INFO"),
                            log.get("message", ""),
                            json.dumps(log.get("metadata", {})),
                            log.get("trace_id"),
                            log.get("span_id")
                        )
                        for log in logs
                    ]
                )
            
            # Forward to processed topic for anomaly detection
            batch_message = {
                "service_name": service_name,
                "log_count": len(logs),
                "logs": logs,
                "processed_at": datetime.now(timezone.utc).isoformat()
            }
            
            await self.producer.send_and_wait(
                settings.kafka_processed_topic,
                value=batch_message,
                key=service_name
            )
            
            logger.debug(
                "batch_processed",
                service=service_name,
                count=len(logs)
            )
            
        except Exception as e:
            logger.error(
                "batch_processing_failed",
                service=service_name,
                count=len(logs),
                error=str(e)
            )
    
    async def run(self) -> None:
        """Main consumer loop."""
        await self.start()
        
        try:
            async for message in self.consumer:
                if not self._running:
                    break
                
                try:
                    log_entry = message.value
                    service_name = log_entry.get("service_name", "unknown")
                    
                    # Add to buffer
                    flushed = await self.buffer.add(service_name, log_entry)
                    
                    # If buffer forced flush, process immediately
                    if flushed:
                        await self._process_batch(service_name, flushed)
                    
                except Exception as e:
                    logger.error(
                        "message_processing_failed",
                        error=str(e),
                        offset=message.offset
                    )
        
        finally:
            await self.stop()


async def main():
    """Main entry point."""
    processor = LogProcessor()
    
    # Handle shutdown signals
    loop = asyncio.get_event_loop()
    
    def signal_handler():
        logger.info("Shutdown signal received")
        asyncio.create_task(processor.stop())
    
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, signal_handler)
    
    await processor.run()


if __name__ == "__main__":
    asyncio.run(main())
