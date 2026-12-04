#!/bin/sh
set -eu
mkdir -p /backups
while true; do
  stamp=$(date -u +%Y%m%d-%H%M%S)
  pg_dump -Fc -f "/backups/db-${stamp}.dump"
  tar -czf "/backups/media-${stamp}.tar.gz" -C /media .
  find /backups -type f -mtime +14 -delete
  sleep 86400
done
