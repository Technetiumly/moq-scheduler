#!/usr/bin/env bash
# Wait for dockerd to be ready, then print container status (for self-check after a WSL restart).
set -uo pipefail
for _ in $(seq 1 30); do
  docker info >/dev/null 2>&1 && break
  sleep 1
done
docker ps --format 'table {{.Names}}\t{{.Status}}'
