#!/bin/sh
set -eu

: "${DATABASE_URL:?set DATABASE_URL}"
OUT="${1:-backup-$(date -u +%Y%m%dT%H%M%SZ).dump}"

pg_dump "$DATABASE_URL" --format=custom --file="$OUT"
echo "backup written to $OUT"
