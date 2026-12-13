#!/usr/bin/env bash
# Backup SQLite database safely (uses SQLite .backup — atomic).
set -euo pipefail

DB_PATH="${DATABASE_PATH:-data/workspace.db}"
BACKUP_DIR="${BACKUP_DIR:-backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")

if [[ ! -f "$DB_PATH" ]]; then
  echo "ERROR: DB not found at $DB_PATH"
  exit 1
fi

mkdir -p "$BACKUP_DIR"

BACKUP_FILE="$BACKUP_DIR/workspace_${TIMESTAMP}.db"
echo "Backing up $DB_PATH → $BACKUP_FILE"

sqlite3 "$DB_PATH" ".backup '$BACKUP_FILE'"

# gzip to save space
gzip "$BACKUP_FILE"
echo "Compressed: ${BACKUP_FILE}.gz"

# Retention cleanup
find "$BACKUP_DIR" -name "workspace_*.db.gz" -mtime +"$RETENTION_DAYS" -delete
echo "Cleaned backups older than ${RETENTION_DAYS} days."

echo "✅ Backup complete."
