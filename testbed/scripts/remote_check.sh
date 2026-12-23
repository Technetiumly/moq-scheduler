#!/usr/bin/env bash
# Run on the target Linux server: testbed environment self-check.
# Usage (from local machine): ssh user@host 'bash -s' < scripts/remote_check.sh
set -uo pipefail

echo "== system =="
hostname
. /etc/os-release 2>/dev/null && echo "os=$PRETTY_NAME"
uname -r
echo "cpu=$(nproc)"
free -h | head -2
df -h / | tail -1

echo
echo "== tools =="
for t in docker ffmpeg tc git cargo rustc python3 curl jq nsenter; do
  printf "%-8s %s\n" "$t" "$(command -v "$t" || echo MISSING)"
done

echo
echo "== docker =="
docker --version 2>&1
docker compose version 2>&1 | head -1
systemctl is-active docker 2>&1

echo
echo "== netem =="
tc -V 2>&1
modinfo sch_netem 2>/dev/null | head -1 || echo "modinfo n/a"
sysctl net.core.rmem_max 2>/dev/null

echo
echo "== sudo =="
sudo -n true 2>&1 && echo "passwordless yes" || echo "passwordless no"

echo
echo "== gpu =="
nvidia-smi --query-gpu=name --format=csv,noheader 2>&1 | head -2 || true

echo
echo "== registry =="
for u in \
  https://registry-1.docker.io/v2/ \
  https://docker.m.daocloud.io/v2/ \
  https://docker.1panel.live/v2/
do
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 6 "$u" 2>/dev/null || true)
  echo "${code:-000}  $u"
done
