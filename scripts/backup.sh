#!/usr/bin/env bash
# Logical backup of the MedOps database from the Compose stack -> ./backups/medops-<UTC>.dump
# Custom format (-Fc): compressed, restorable table by table with pg_restore.
# The dump is copied out with `docker compose cp`, never through a shell pipe: Windows
# PowerShell 5.1 re-encodes piped/redirected bytes and silently corrupts binary dumps.
set -euo pipefail
export MSYS_NO_PATHCONV=1 # Git Bash: don't rewrite /tmp paths meant for the container
cd "$(dirname "$0")/.."
mkdir -p backups
stamp=$(date -u +%Y%m%dT%H%M%SZ)
docker compose exec -T db pg_dump -U medops -d medops -Fc -f /tmp/medops.dump
docker compose cp db:/tmp/medops.dump "backups/medops-$stamp.dump"
docker compose exec -T db rm -f /tmp/medops.dump
echo "backups/medops-$stamp.dump ($(wc -c < "backups/medops-$stamp.dump") bytes)"
