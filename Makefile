.PHONY: help build up down logs demo clean test

# Default target
help:
	@echo "IntelliLog - Real-Time Log Intelligence Platform"
	@echo ""
	@echo "Usage:"
	@echo "  make build     - Build all Docker images"
	@echo "  make up        - Start all services"
	@echo "  make down      - Stop all services"
	@echo "  make demo      - Start with log generator"
	@echo "  make logs      - View logs from all services"
	@echo "  make clean     - Remove all containers and volumes"
	@echo "  make test      - Run tests"
	@echo ""
	@echo "Individual services:"
	@echo "  make kafka     - View Kafka logs"
	@echo "  make backend   - View backend logs"
	@echo "  make frontend  - View frontend logs"
	@echo ""

# Build all images
build:
	docker-compose build

# Start all services
up:
	docker-compose up -d
	@echo ""
	@echo "✅ IntelliLog is starting..."
	@echo ""
	@echo "Services:"
	@echo "  Dashboard:  http://localhost:3000"
	@echo "  API Docs:   http://localhost:8000/docs"
	@echo "  MailHog:    http://localhost:8025"
	@echo ""
	@echo "Run 'make logs' to view service logs"
	@echo "Run 'make demo' to start with log generator"

# Stop all services
down:
	docker-compose down

# Start with demo log generator
demo:
	docker-compose --profile demo up -d
	@echo ""
	@echo "✅ IntelliLog is starting with demo mode..."
	@echo ""
	@echo "Log generator is producing sample logs with anomaly injection."
	@echo ""
	@echo "Services:"
	@echo "  Dashboard:  http://localhost:3000"
	@echo "  API Docs:   http://localhost:8000/docs"
	@echo "  MailHog:    http://localhost:8025"

# View all logs
logs:
	docker-compose logs -f

# View specific service logs
kafka:
	docker-compose logs -f kafka

backend:
	docker-compose logs -f backend log-processor anomaly-detector

frontend:
	docker-compose logs -f frontend

alerting:
	docker-compose logs -f alerting

# Clean everything
clean:
	docker-compose down -v --remove-orphans
	docker system prune -f

# Development mode - rebuild and start
dev: build up

# Restart a specific service
restart-%:
	docker-compose restart $*

# Scale a service
scale-%:
	docker-compose up -d --scale $*=3

# Database shell
db-shell:
	docker-compose exec db psql -U intellilog -d intellilog

# Redis CLI
redis-cli:
	docker-compose exec redis redis-cli

# Kafka topics
kafka-topics:
	docker-compose exec kafka /opt/kafka/bin/kafka-topics.sh --list --bootstrap-server localhost:9092

# Health check
health:
	@echo "Checking service health..."
	@curl -s http://localhost:8000/health | jq . || echo "Backend not responding"
	@echo ""

# Generate sample logs manually
send-log:
	curl -X POST http://localhost:8000/api/logs/ \
		-H "Content-Type: application/json" \
		-d '{"service_name": "test-service", "level": "INFO", "message": "Test log message"}'

# Send error log
send-error:
	curl -X POST http://localhost:8000/api/logs/ \
		-H "Content-Type: application/json" \
		-d '{"service_name": "test-service", "level": "ERROR", "message": "Test error message"}'
