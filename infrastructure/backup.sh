#!/bin/sh
set -eu
umask 077
while :; do
  base="/backups/edureach-$(date -u +%Y%m%dT%H%M%SZ)"
  pg_dump -Fc -f "$base.dump"
  pg_restore -l "$base.dump" >/dev/null
  tar -czf "$base.tar.gz" -C /uploads .
  touch "$base.ok"
  if [ "${1:-}" = once ]; then exit 0; fi
  sleep 86400
done
