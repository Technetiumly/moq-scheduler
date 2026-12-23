#!/usr/bin/env bash
set -uo pipefail

echo "== IPv4 resolution =="
for h in docker.1panel.live dockerproxy.net; do
  echo "-- $h"
  getent ahostsv4 "$h" | head -3 || true
done

echo
echo "== moq --listen? =="
docker run --rm docker.1panel.live/moqdev/moq:latest --help 2>&1 | grep -i -A2 'listen' | head -30 || true

echo
echo "== Registry hosts currently in /etc/hosts =="
grep -E 'docker.1panel.live|dockerproxy.net' /etc/hosts || echo "(none)"
