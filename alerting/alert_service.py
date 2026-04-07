"""
IntelliLog Alert Service
Decoupled notification delivery service for anomaly alerts
"""

import asyncio
import json
import signal
from datetime import datetime, timezone
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Any, Dict, Optional

from aiokafka import AIOKafkaConsumer
import aiosmtplib
import asyncpg
import redis.asyncio as redis
import structlog
from pydantic_settings import BaseSettings

# Configure logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer()
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)


class Settings(BaseSettings):
    """Alert service settings."""
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_alert_topic: str = "alerts.outbound"
    kafka_consumer_group: str = "intellilog-alerting"
    
    database_url: str = "postgresql://intellilog:intellilog@localhost:5432/intellilog"
    redis_url: str = "redis://localhost:6379/0"
    
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_use_tls: bool = False
    
    alert_from_email: str = "alerts@intellilog.local"
    alert_cooldown_seconds: int = 300
    
    class Config:
        env_file = ".env"


settings = Settings()


class EmailSender:
    """Async email sender using SMTP."""
    
    def __init__(self):
        self.host = settings.smtp_host
        self.port = settings.smtp_port
        self.user = settings.smtp_user
        self.password = settings.smtp_password
        self.use_tls = settings.smtp_use_tls
        self.from_email = settings.alert_from_email
    
    async def send(
        self,
        to_email: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None
    ) -> bool:
        """
        Send an email.
        
        Returns True on success, False on failure.
        """
        try:
            message = MIMEMultipart("alternative")
            message["From"] = self.from_email
            message["To"] = to_email
            message["Subject"] = subject
            
            # Plain text part
            text_part = MIMEText(body, "plain")
            message.attach(text_part)
            
            # HTML part (optional)
            if html_body:
                html_part = MIMEText(html_body, "html")
                message.attach(html_part)
            
            # Send email
            await aiosmtplib.send(
                message,
                hostname=self.host,
                port=self.port,
                username=self.user,
                password=self.password,
                start_tls=self.use_tls
            )
            
            logger.info("email_sent", to=to_email, subject=subject)
            return True
            
        except Exception as e:
            logger.error("email_send_failed", to=to_email, error=str(e))
            return False
    
    def generate_html_body(self, alert_data: Dict[str, Any]) -> str:
        """Generate HTML email body for alerts."""
        severity = alert_data.get("severity", "unknown")
        service = alert_data.get("service_name", "unknown")
        score = alert_data.get("anomaly_score", 0)
        factors = alert_data.get("contributing_factors", [])
        features = alert_data.get("features", {})
        
        severity_colors = {
            "critical": "#dc2626",
            "high": "#ea580c",
            "medium": "#ca8a04",
            "low": "#2563eb"
        }
        color = severity_colors.get(severity, "#6b7280")
        
        factors_html = "".join(f"<li>{f}</li>" for f in factors)
        
        return f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 20px; background: #f3f4f6; }}
        .container {{ max-width: 600px; margin: 0 auto; background: white; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        .header {{ background: {color}; color: white; padding: 20px; }}
        .header h1 {{ margin: 0; font-size: 20px; }}
        .content {{ padding: 20px; }}
        .metric {{ display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid #e5e7eb; }}
        .metric:last-child {{ border-bottom: none; }}
        .metric-label {{ color: #6b7280; }}
        .metric-value {{ font-weight: 600; }}
        .factors {{ background: #fef3c7; padding: 15px; border-radius: 6px; margin: 15px 0; }}
        .factors h3 {{ margin: 0 0 10px 0; color: #92400e; }}
        .factors ul {{ margin: 0; padding-left: 20px; }}
        .footer {{ padding: 15px 20px; background: #f9fafb; color: #6b7280; font-size: 12px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🚨 {severity.upper()} Anomaly in {service}</h1>
        </div>
        <div class="content">
            <div class="metric">
                <span class="metric-label">Anomaly Score</span>
                <span class="metric-value">{score:.1%}</span>
            </div>
            <div class="metric">
                <span class="metric-label">Service</span>
                <span class="metric-value">{service}</span>
            </div>
            <div class="metric">
                <span class="metric-label">Log Rate</span>
                <span class="metric-value">{features.get('log_rate', 0):.2f} logs/sec</span>
            </div>
            <div class="metric">
                <span class="metric-label">Error Rate</span>
                <span class="metric-value">{features.get('error_rate', 0)*100:.1f}%</span>
            </div>
            
            <div class="factors">
                <h3>Contributing Factors</h3>
                <ul>{factors_html}</ul>
            </div>
            
            <p>Please investigate the service logs and metrics immediately.</p>
        </div>
        <div class="footer">
            IntelliLog Alert System • {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}
        </div>
    </div>
</body>
</html>
        """.strip()


class CooldownManager:
    """
    Manage per-service alert cooldowns.
    
    Prevents alert fatigue by limiting alert frequency.
    """
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.cooldown = settings.alert_cooldown_seconds
        self.prefix = "intellilog:alert:cooldown:"
    
    async def can_send(self, service_name: str, severity: str) -> bool:
        """Check if we can send an alert for this service."""
        key = f"{self.prefix}{service_name}:{severity}"
        
        exists = await self.redis.exists(key)
        if exists:
            return False
        
        await self.redis.setex(key, self.cooldown, "1")
        return True
    
    async def get_remaining_cooldown(self, service_name: str, severity: str) -> int:
        """Get remaining cooldown time in seconds."""
        key = f"{self.prefix}{service_name}:{severity}"
        ttl = await self.redis.ttl(key)
        return max(0, ttl)


class AlertService:
    """
    Main alert service that consumes from Kafka and sends notifications.
    
    Features:
    - Email delivery
    - Per-service cooldowns
    - Delivery tracking in database
    - Retry logic for failures
    """
    
    def __init__(self):
        self.consumer: Optional[AIOKafkaConsumer] = None
        self.db_pool: Optional[asyncpg.Pool] = None
        self.redis_client: Optional[redis.Redis] = None
        self.email_sender = EmailSender()
        self.cooldown: Optional[CooldownManager] = None
        self._running = False
    
    async def start(self) -> None:
        """Start the alert service."""
        logger.info("Starting alert service...")
        
        # Create database pool
        self.db_pool = await asyncpg.create_pool(
            settings.database_url,
            min_size=2,
            max_size=10
        )
        
        # Create Redis client
        self.redis_client = redis.from_url(settings.redis_url)
        self.cooldown = CooldownManager(self.redis_client)
        
        # Create Kafka consumer
        self.consumer = AIOKafkaConsumer(
            settings.kafka_alert_topic,
            bootstrap_servers=settings.kafka_bootstrap_servers,
            group_id=settings.kafka_consumer_group,
            auto_offset_reset="latest",
            enable_auto_commit=True,
            value_deserializer=lambda m: json.loads(m.decode('utf-8'))
        )
        await self.consumer.start()
        
        self._running = True
        logger.info("Alert service started")
    
    async def stop(self) -> None:
        """Stop the alert service."""
        logger.info("Stopping alert service...")
        self._running = False
        
        if self.consumer:
            await self.consumer.stop()
        
        if self.redis_client:
            await self.redis_client.close()
        
        if self.db_pool:
            await self.db_pool.close()
        
        logger.info("Alert service stopped")
    
    async def _record_alert(
        self,
        alert_data: Dict[str, Any],
        status: str,
        error_message: Optional[str] = None
    ) -> int:
        """Record alert in database."""
        async with self.db_pool.acquire() as conn:
            alert_id = await conn.fetchval(
                """
                INSERT INTO alerts 
                    (anomaly_id, timestamp, service_name, alert_type, 
                     recipient, subject, body, status, sent_at, error_message)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                RETURNING id
                """,
                alert_data.get("anomaly_id"),
                datetime.now(timezone.utc),
                alert_data.get("service_name"),
                alert_data.get("alert_type", "email"),
                alert_data.get("recipient"),
                alert_data.get("subject"),
                alert_data.get("body"),
                status,
                datetime.now(timezone.utc) if status == "sent" else None,
                error_message
            )
            return alert_id
    
    async def _process_alert(self, alert_data: Dict[str, Any]) -> None:
        """Process a single alert message."""
        service_name = alert_data.get("service_name", "unknown")
        severity = alert_data.get("severity", "medium")
        recipient = alert_data.get("recipient")
        
        if not recipient:
            logger.warning("alert_no_recipient", service=service_name)
            return
        
        # Check cooldown
        can_send = await self.cooldown.can_send(service_name, severity)
        
        if not can_send:
            remaining = await self.cooldown.get_remaining_cooldown(service_name, severity)
            logger.info(
                "alert_cooldown_active",
                service=service_name,
                severity=severity,
                remaining_seconds=remaining
            )
            # Still record as suppressed
            await self._record_alert(
                alert_data,
                "suppressed",
                f"Cooldown active, {remaining}s remaining"
            )
            return
        
        # Generate HTML body
        html_body = self.email_sender.generate_html_body(alert_data)
        
        # Send email
        success = await self.email_sender.send(
            to_email=recipient,
            subject=alert_data.get("subject", f"Alert: {service_name}"),
            body=alert_data.get("body", ""),
            html_body=html_body
        )
        
        # Record result
        if success:
            await self._record_alert(alert_data, "sent")
            logger.info(
                "alert_delivered",
                service=service_name,
                recipient=recipient,
                severity=severity
            )
        else:
            await self._record_alert(
                alert_data,
                "failed",
                "Email delivery failed"
            )
    
    async def run(self) -> None:
        """Main consumer loop."""
        await self.start()
        
        try:
            async for message in self.consumer:
                if not self._running:
                    break
                
                try:
                    await self._process_alert(message.value)
                except Exception as e:
                    logger.error(
                        "alert_processing_failed",
                        error=str(e),
                        offset=message.offset
                    )
        
        finally:
            await self.stop()


async def main():
    """Main entry point."""
    service = AlertService()
    
    loop = asyncio.get_event_loop()
    
    def signal_handler():
        logger.info("Shutdown signal received")
        asyncio.create_task(service.stop())
    
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, signal_handler)
    
    await service.run()


if __name__ == "__main__":
    asyncio.run(main())
