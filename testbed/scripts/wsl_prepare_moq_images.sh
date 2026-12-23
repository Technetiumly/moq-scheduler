#!/usr/bin/env bash
set -uo pipefail

IMG="docker.1panel.live/moqdev/moq:latest"
RELAY_IMG="docker.1panel.live/moqdev/moq-relay:latest"

echo "== moq --help =="
docker run --rm "$IMG" --help 2>&1 | head -60

echo
echo "== pull relay =="
docker pull "$RELAY_IMG" 2>&1 | tail -6

echo
echo "== relay config =="
docker image inspect "$RELAY_IMG" --format 'entry={{json .Config.Entrypoint}} cmd={{json .Config.Cmd}}'
docker rm -f moqrelayimg >/dev/null 2>&1 || true
docker create --name moqrelayimg "$RELAY_IMG" >/dev/null
docker export moqrelayimg | tar -tv 2>/dev/null | grep -E 'bin/|etc/|toml' | head -25
