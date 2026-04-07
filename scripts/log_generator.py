#!/usr/bin/env python3
"""
IntelliLog Demo Log Generator
Generates realistic log streams with configurable anomaly injection
"""

import json
import os
import random
import signal
import sys
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from confluent_kafka import Producer
from faker import Faker

# Configuration
KAFKA_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
TOPIC = os.getenv("KAFKA_TOPIC", "logs.raw")
GENERATION_RATE = float(os.getenv("GENERATION_RATE", "10"))  # logs per second
ANOMALY_PROBABILITY = float(os.getenv("ANOMALY_PROBABILITY", "0.05"))

fake = Faker()

# Service definitions
SERVICES = [
    {
        "name": "api-gateway",
        "endpoints": ["/api/users", "/api/products", "/api/orders", "/api/auth", "/api/health"],
        "normal_error_rate": 0.02,
        "log_patterns": [
            "Request {method} {endpoint} completed in {ms}ms",
            "Incoming request from {ip}",
            "Response sent: {status}",
            "Rate limit check passed for {user_id}",
            "Authentication token validated",
        ]
    },
    {
        "name": "auth-service",
        "endpoints": ["/login", "/logout", "/refresh", "/verify", "/register"],
        "normal_error_rate": 0.03,
        "log_patterns": [
            "User {user_id} login attempt",
            "JWT token generated for {user_id}",
            "Password validation completed",
            "Session created: {session_id}",
            "OAuth callback received from {provider}",
        ]
    },
    {
        "name": "user-service",
        "endpoints": ["/users", "/users/{id}", "/profile", "/preferences"],
        "normal_error_rate": 0.01,
        "log_patterns": [
            "User profile fetched for {user_id}",
            "User preferences updated",
            "Profile picture uploaded: {size}KB",
            "User search query: {query}",
            "Account settings modified",
        ]
    },
    {
        "name": "payment-service",
        "endpoints": ["/charge", "/refund", "/subscribe", "/webhook"],
        "normal_error_rate": 0.04,
        "log_patterns": [
            "Payment initiated: ${amount}",
            "Stripe webhook received: {event_type}",
            "Subscription renewed for {user_id}",
            "Refund processed: ${amount}",
            "Payment method validated",
        ]
    },
    {
        "name": "notification-service",
        "endpoints": ["/send", "/batch", "/templates", "/preferences"],
        "normal_error_rate": 0.02,
        "log_patterns": [
            "Email queued for {recipient}",
            "Push notification sent to {device_count} devices",
            "SMS delivered to {phone}",
            "Notification template rendered: {template_id}",
            "Batch notification job started: {batch_size} recipients",
        ]
    }
]

# Error patterns for anomaly injection
ERROR_PATTERNS = [
    "Connection refused to database",
    "Timeout waiting for response from {service}",
    "Out of memory error in worker process",
    "SSL certificate verification failed",
    "Rate limit exceeded for {ip}",
    "Database connection pool exhausted",
    "Redis cluster node unreachable",
    "Kafka producer buffer full",
    "Circuit breaker opened for {service}",
    "Request payload too large: {size}MB",
    "Invalid authentication token",
    "Permission denied for resource {resource}",
    "Service unavailable: {service}",
    "Deadlock detected in transaction",
    "Memory allocation failed",
]

# Anomaly scenarios
ANOMALY_SCENARIOS = [
    {
        "name": "error_spike",
        "description": "Sudden increase in errors",
        "error_rate": 0.5,
        "duration_logs": 50,
    },
    {
        "name": "log_flood",
        "description": "Massive increase in log volume",
        "rate_multiplier": 10,
        "duration_logs": 100,
    },
    {
        "name": "repeated_error",
        "description": "Same error repeated many times",
        "error_message": "Connection refused to database",
        "duration_logs": 30,
    },
    {
        "name": "slow_responses",
        "description": "High latency warnings",
        "latency_range": (2000, 10000),
        "duration_logs": 40,
    },
]


class LogGenerator:
    def __init__(self):
        self.producer = Producer({
            'bootstrap.servers': KAFKA_SERVERS,
            'queue.buffering.max.messages': 100000,
            'queue.buffering.max.ms': 100,
        })
        self.running = True
        self.current_anomaly = None
        self.anomaly_logs_remaining = 0
        self.logs_generated = 0
        
    def delivery_callback(self, err, msg):
        if err:
            print(f"Message delivery failed: {err}")
    
    def generate_normal_log(self, service: Dict) -> Dict[str, Any]:
        """Generate a normal log entry."""
        level = random.choices(
            ["DEBUG", "INFO", "WARNING", "ERROR"],
            weights=[0.1, 0.7, 0.15, service["normal_error_rate"]]
        )[0]
        
        pattern = random.choice(service["log_patterns"])
        
        # Fill in pattern placeholders
        message = pattern.format(
            method=random.choice(["GET", "POST", "PUT", "DELETE"]),
            endpoint=random.choice(service["endpoints"]),
            ms=random.randint(10, 500),
            ip=fake.ipv4(),
            status=random.choice([200, 201, 204, 301, 400, 404]),
            user_id=fake.uuid4()[:8],
            session_id=fake.uuid4()[:12],
            provider=random.choice(["google", "github", "facebook"]),
            size=random.randint(10, 5000),
            query=fake.word(),
            amount=round(random.uniform(10, 500), 2),
            event_type=random.choice(["payment_intent.succeeded", "invoice.paid", "charge.failed"]),
            recipient=fake.email(),
            device_count=random.randint(1, 10),
            phone=fake.phone_number(),
            template_id=f"tpl_{fake.uuid4()[:8]}",
            batch_size=random.randint(100, 10000),
        )
        
        if level == "ERROR":
            message = random.choice(ERROR_PATTERNS).format(
                service=random.choice([s["name"] for s in SERVICES]),
                ip=fake.ipv4(),
                size=random.randint(10, 100),
                resource=f"/{fake.word()}/{fake.uuid4()[:8]}",
            )
        
        trace_id = fake.uuid4() if random.random() < 0.3 else None
        
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "service_name": service["name"],
            "level": level,
            "message": message,
            "metadata": {
                "host": f"{service['name']}-{random.randint(1, 5)}",
                "version": f"1.{random.randint(0, 9)}.{random.randint(0, 20)}",
            },
            "trace_id": trace_id,
            "span_id": fake.uuid4()[:16] if trace_id else None,
        }
    
    def generate_anomaly_log(self, service: Dict) -> Dict[str, Any]:
        """Generate a log entry during an anomaly scenario."""
        scenario = self.current_anomaly
        
        if scenario["name"] == "error_spike":
            level = random.choices(
                ["WARNING", "ERROR", "CRITICAL"],
                weights=[0.2, 0.6, 0.2]
            )[0]
            message = random.choice(ERROR_PATTERNS).format(
                service=random.choice([s["name"] for s in SERVICES]),
                ip=fake.ipv4(),
                size=random.randint(10, 100),
                resource=f"/{fake.word()}/{fake.uuid4()[:8]}",
            )
        
        elif scenario["name"] == "repeated_error":
            level = "ERROR"
            message = scenario["error_message"]
        
        elif scenario["name"] == "slow_responses":
            level = "WARNING"
            latency = random.randint(*scenario["latency_range"])
            message = f"Slow response detected: {latency}ms for {random.choice(service['endpoints'])}"
        
        else:
            return self.generate_normal_log(service)
        
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "service_name": service["name"],
            "level": level,
            "message": message,
            "metadata": {
                "host": f"{service['name']}-{random.randint(1, 5)}",
                "version": f"1.{random.randint(0, 9)}.{random.randint(0, 20)}",
                "anomaly": True,
            },
            "trace_id": fake.uuid4() if random.random() < 0.5 else None,
            "span_id": fake.uuid4()[:16] if random.random() < 0.5 else None,
        }
    
    def maybe_start_anomaly(self):
        """Randomly start an anomaly scenario."""
        if self.current_anomaly is None and random.random() < ANOMALY_PROBABILITY:
            self.current_anomaly = random.choice(ANOMALY_SCENARIOS)
            self.anomaly_logs_remaining = self.current_anomaly.get("duration_logs", 50)
            print(f"🚨 Starting anomaly: {self.current_anomaly['name']} - {self.current_anomaly['description']}")
    
    def generate_log(self) -> Dict[str, Any]:
        """Generate a single log entry."""
        service = random.choice(SERVICES)
        
        self.maybe_start_anomaly()
        
        if self.current_anomaly and self.anomaly_logs_remaining > 0:
            log = self.generate_anomaly_log(service)
            self.anomaly_logs_remaining -= 1
            if self.anomaly_logs_remaining <= 0:
                print(f"✅ Anomaly ended: {self.current_anomaly['name']}")
                self.current_anomaly = None
        else:
            log = self.generate_normal_log(service)
        
        return log
    
    def send_log(self, log: Dict[str, Any]):
        """Send a log to Kafka."""
        self.producer.produce(
            TOPIC,
            key=log["service_name"].encode('utf-8'),
            value=json.dumps(log).encode('utf-8'),
            callback=self.delivery_callback
        )
        self.logs_generated += 1
    
    def run(self):
        """Main generation loop."""
        print(f"🚀 Starting log generator")
        print(f"   Kafka: {KAFKA_SERVERS}")
        print(f"   Topic: {TOPIC}")
        print(f"   Rate: {GENERATION_RATE} logs/sec")
        print(f"   Anomaly probability: {ANOMALY_PROBABILITY * 100}%")
        print()
        
        interval = 1.0 / GENERATION_RATE
        last_stats_time = time.time()
        
        while self.running:
            try:
                # Generate and send log
                log = self.generate_log()
                self.send_log(log)
                
                # Handle rate multiplier during log flood anomaly
                if self.current_anomaly and self.current_anomaly.get("name") == "log_flood":
                    multiplier = self.current_anomaly.get("rate_multiplier", 1)
                    for _ in range(multiplier - 1):
                        self.send_log(self.generate_log())
                
                # Flush periodically
                self.producer.poll(0)
                
                # Print stats every 10 seconds
                if time.time() - last_stats_time >= 10:
                    print(f"📊 Generated {self.logs_generated} logs total")
                    last_stats_time = time.time()
                
                # Rate limiting
                time.sleep(interval)
                
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"Error generating log: {e}")
                time.sleep(1)
        
        print("\n🛑 Shutting down...")
        self.producer.flush()
        print(f"✅ Final count: {self.logs_generated} logs generated")
    
    def stop(self):
        self.running = False


def main():
    generator = LogGenerator()
    
    def signal_handler(sig, frame):
        generator.stop()
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Wait for Kafka to be ready
    print("⏳ Waiting for Kafka to be ready...")
    time.sleep(10)
    
    generator.run()


if __name__ == "__main__":
    main()
