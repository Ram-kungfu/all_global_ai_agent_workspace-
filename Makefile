.PHONY: help install dev run test test-verbose lint clean docker-build docker-up docker-down docker-logs backup restore health

help:
	@echo "Master Workspace — Makefile commands:"
	@echo "  make install        → install python dependencies"
	@echo "  make dev            → run dev server (hot reload)"
	@echo "  make run            → run production server"
	@echo "  make test           → run all tests"
	@echo "  make test-verbose   → run tests with full output"
	@echo "  make clean          → clean pycache, db, temp"
	@echo "  make docker-build   → build docker image"
	@echo "  make docker-up      → start docker container"
	@echo "  make docker-down    → stop docker container"
	@echo "  make docker-logs    → tail docker logs"
	@echo "  make backup         → backup database"
	@echo "  make restore        → restore database (prompts file)"
	@echo "  make health         → check service health"

install:
	pip install --upgrade pip
	pip install -r requirements.txt
	pip install pytest pytest-asyncio

dev:
	uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

run:
	uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1

test:
	pytest tests/ -v --tb=short

test-verbose:
	pytest tests/ -vv -s --tb=long

clean:
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	rm -rf .pytest_cache .coverage htmlcov
	@echo "Cleaned."

docker-build:
	docker build -t master-workspace:1.7 .

docker-up:
	docker compose up -d

docker-down:
	docker compose down

docker-logs:
	docker compose logs -f workspace

backup:
	bash scripts/backup_db.sh

restore:
	bash scripts/restore_db.sh

health:
	bash scripts/health_check.sh
