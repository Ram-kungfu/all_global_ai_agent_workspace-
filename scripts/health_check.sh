#!/usr/bin/env bash
# Full health check — server, DB, optional external services.
set -uo pipefail

HOST="${HOST:-http://localhost:8000}"
FAIL=0

echo "=== Master Workspace Health Check ==="
echo

# 1) Server reachable
echo -n "Server reachable: "
if curl -fsS "$HOST/health" >/dev/null 2>&1; then
  echo "✅"
else
  echo "❌"
  FAIL=1
fi

# 2) /health details
echo
echo "--- /health ---"
curl -fsS "$HOST/health" 2>/dev/null | python3 -m json.tool || echo "❌ Could not read /health"
echo

# 3) Database
echo -n "Database file: "
DB_PATH="${DATABASE_PATH:-data/workspace.db}"
if [[ -f "$DB_PATH" ]]; then
  SIZE=$(du -h "$DB_PATH" | cut -f1)
  echo "✅ ($DB_PATH, $SIZE)"
  echo -n "DB integrity: "
  if sqlite3 "$DB_PATH" "PRAGMA integrity_check;" 2>/dev/null | grep -q "ok"; then
    echo "✅"
  else
    echo "❌"
    FAIL=1
  fi
else
  echo "❌ (not found: $DB_PATH)"
  FAIL=1
fi

# 4) Disk space
echo -n "Disk free: "
DISK=$(df -h . | awk 'NR==2 {print $4}')
echo "$DISK"

# 5) ffmpeg (voice)
echo -n "ffmpeg installed: "
if command -v ffmpeg >/dev/null 2>&1; then
  echo "✅"
else
  echo "⚠️  (voice TTS will fail)"
fi

echo
if [[ $FAIL -eq 0 ]]; then
  echo "✅ All critical checks passed."
  exit 0
else
  echo "❌ Some checks failed."
  exit 1
fi
