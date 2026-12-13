#!/usr/bin/env bash
# One-shot VPS deploy script (Ubuntu 22.04/24.04).
# Assumes Docker + docker compose already installed.
set -euo pipefail

cd "$(dirname "$0")"

echo "🚀 Master Workspace — Deploy"
echo

# 1) Check .env
if [[ ! -f ".env" ]]; then
  echo "❌ .env not found. Copy .env.production.example → .env and fill values."
  exit 1
fi

# 2) Sanity: required keys
required=(LLM_API_KEY)
for key in "${required[@]}"; do
  if ! grep -q "^${key}=" .env || grep -q "^${key}=$" .env; then
    echo "❌ Missing required key: $key"
    exit 1
  fi
done

# 3) Safety backup if db exists
if [[ -f "data/workspace.db" ]]; then
  echo "📦 Backing up current DB before deploy…"
  bash scripts/backup_db.sh
fi

# 4) Build + restart
echo "🔨 Building image…"
docker compose build

echo "🔄 Restarting container…"
docker compose up -d

# 5) Wait for health
echo "⏳ Waiting for health check…"
for i in {1..30}; do
  if curl -fsS http://localhost:8000/health >/dev/null 2>&1; then
    echo "✅ Health OK"
    break
  fi
  sleep 2
  if [[ $i -eq 30 ]]; then
    echo "❌ Health check timed out. Logs:"
    docker compose logs --tail=50
    exit 1
  fi
done

echo
echo "✅ Deploy complete. Container running."
echo "   → Dashboard:   http://localhost:8000/"
echo "   → API docs:    http://localhost:8000/docs"
echo "   → Health:      http://localhost:8000/health"
