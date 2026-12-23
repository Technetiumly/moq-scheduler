#!/usr/bin/env bash
# Run as root inside WSL Ubuntu: copy testbed to ~/, then build and start.
set -euo pipefail

SRC=/mnt/d/USB_Disk/MoQ/testbed
DST=/root/moq-testbed

echo "==> Copy to $DST"
rm -rf "$DST"
cp -a "$SRC" "$DST"
cd "$DST"

echo "==> docker compose build"
docker compose build

echo "==> docker compose up -d"
docker compose up -d

echo "==> Status"
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Networks}}'
