#!/bin/sh
set -eu

: "${DATABASE_URL:?set DATABASE_URL}"
: "${1:?usage: restore.sh <dump-file>}"

pg_restore --clean --if-exists --dbname="$DATABASE_URL" "$1"
echo "restore complete"
