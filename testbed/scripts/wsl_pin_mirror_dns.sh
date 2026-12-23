#!/usr/bin/env bash
# WSL DNS sometimes returns only IPv6 and WSL has no IPv6 route. Pin registry A records in /etc/hosts.
set -euo pipefail

pin() {
  local h=$1 ip
  ip=$(getent ahostsv4 "$h" | awk 'NR==1{print $1}')
  [ -n "$ip" ] || { echo "no A record: $h" >&2; return 1; }
  if grep -qE "[[:space:]]${h}$" /etc/hosts; then
    sed -i -E "s|^[0-9.]+[[:space:]]+${h}$|${ip} ${h}|" /etc/hosts
  else
    echo "${ip} ${h}" >> /etc/hosts
  fi
  echo "pinned ${ip} ${h}"
}

pin docker.1panel.live
pin dockerproxy.net

echo
echo "== /etc/hosts =="
grep -E 'docker.1panel.live|dockerproxy.net' /etc/hosts

echo
echo "== pull relay =="
docker pull docker.1panel.live/moqdev/moq-relay 2>&1 | tail -8
