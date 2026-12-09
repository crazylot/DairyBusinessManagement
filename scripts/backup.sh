#!/usr/bin/env sh
# Logical backup of the PostgreSQL database (in addition to Supabase's automatic daily backups).
# Usage: DATABASE_URL=postgresql://user:pass@host:5432/db ./scripts/backup.sh [output_dir]
# Restore: pg_restore --clean --no-owner -d "$DATABASE_URL" backups/dairy_YYYYmmdd_HHMMSS.dump
set -eu
OUT_DIR="${1:-backups}"
mkdir -p "$OUT_DIR"
URL="$(printf '%s' "$DATABASE_URL" | sed 's#postgresql+psycopg://#postgresql://#')"
FILE="$OUT_DIR/dairy_$(date +%Y%m%d_%H%M%S).dump"
pg_dump --format=custom --no-owner --dbname="$URL" --file="$FILE"
echo "Backup written to $FILE"
# keep the newest 30 backups
ls -1t "$OUT_DIR"/dairy_*.dump | tail -n +31 | xargs -r rm --
