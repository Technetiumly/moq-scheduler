#!/usr/bin/env bash
set -uo pipefail
IMG="docker.1panel.live/moqdev/moq:latest"

echo "== image config =="
docker image inspect "$IMG" --format 'os={{.Os}} arch={{.Architecture}} entry={{json .Config.Entrypoint}} cmd={{json .Config.Cmd}} ports={{json .Config.ExposedPorts}}'

echo
echo "== rootfs (top) =="
docker rm -f moqimg >/dev/null 2>&1 || true
docker create --name moqimg "$IMG" >/dev/null
docker export moqimg | tar -t 2>/dev/null | head -40

echo
echo "== Find executables =="
docker export moqimg | tar -tv 2>/dev/null | grep -E 'moq|bin/' | head -30
