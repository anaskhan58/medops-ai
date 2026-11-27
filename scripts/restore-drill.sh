#!/usr/bin/env bash
# Restore drill: restore a dump into a SCRATCH database and compare row counts with the
# live database. Never touches the live database. Usage: scripts/restore-drill.sh [dump]
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
dump=${1:-$(ls -t backups/medops-*.dump | head -1)}
scratch=medops_restore_drill
psql() { docker compose exec -T db psql -U medops -v ON_ERROR_STOP=1 -At "$@"; }

echo "restoring $dump into $scratch"
psql -d postgres -c "DROP DATABASE IF EXISTS $scratch" >/dev/null
psql -d postgres -c "CREATE DATABASE $scratch" >/dev/null
docker compose cp "$dump" db:/tmp/restore.dump
start=$(date +%s)
docker compose exec -T db pg_restore -U medops -d "$scratch" --no-owner --exit-on-error /tmp/restore.dump
echo "pg_restore took $(( $(date +%s) - start )) s"
docker compose exec -T db rm -f /tmp/restore.dump

tables=$(psql -d "$scratch" -c "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1")
status=0
printf '%-22s %10s %10s\n' table live restored
for t in $tables; do
  live=$(psql -d medops -c "SELECT count(*) FROM \"$t\"")
  restored=$(psql -d "$scratch" -c "SELECT count(*) FROM \"$t\"")
  flag=""; [ "$live" = "$restored" ] || { flag="  <-- differs (writes since the backup?)"; status=1; }
  printf '%-22s %10s %10s%s\n' "$t" "$live" "$restored" "$flag"
done
echo "schema revision (restored): $(psql -d "$scratch" -c 'SELECT version_num FROM alembic_version')"
psql -d postgres -c "DROP DATABASE $scratch" >/dev/null
echo "scratch database dropped"
exit $status
