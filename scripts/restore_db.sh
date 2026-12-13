#!/usr/bin/env bash
# Restore database from a .db or .db.gz file.
set -euo pipefail

DB_PATH="${DATABASE_PATH:-data/workspace.db}"
BACKUP_FILE="${1:-}"

if [[ -z "$BACKUP_FILE" ]]; then
  echo "Usage: $0 <backup-file.db|backup-file.db.gz>"
  echo "Available backups:"
  ls -lh backups/ 2>/dev/null || echo "(no backups folder)"
  exit 1
fi

if [[ ! -f "$BACKUP_FILE" ]]; then
  echo "ERROR: File not found: $BACKUP_FILE"
  exit 1
fi

# Safety: backup current DB first
if [[ -f "$DB_PATH" ]]; then
  SAFETY="backups/pre_restore_$(date +%Y%m%d_%H%M%S).db"
  mkdir -p backups
  sqlite3 "$DB_PATH" ".backup '$SAFETY'"
  echo "Safety backup: $SAFETY"
fi

# Decompress if gz
if [[ "$BACKUP_FILE" == *.gz ]]; then
  echo "Decompressing $BACKUP_FILE"
  gunzip -c "$BACKUP_FILE" > "${DB_PATH}.tmp"
  TMP_SRC="${DB_PATH}.tmp"
else
  TMP_SRC="$BACKUP_FILE"
fi

# Verify it's a valid sqlite DB
if ! sqlite3 "$TMP_SRC" "PRAGMA integrity_check;" | grep -q "ok"; then
  echo "ERROR: Not a valid SQLite database."
  rm -f "${DB_PATH}.tmp"
  exit 1
fi

mv "$TMP_SRC" "$DB_PATH"
echo "✅ Restored to $DB_PATH"
echo "⚠️  Restart the server to ensure clean state."
