#!/usr/bin/env bash
# WSL regenerates /etc/hosts on every start; this script pins IPs and pulls within the same session.
set -uo pipefail

add_host() {
  local h=$1 ip=$2
  if grep -qE "[[:space:]]${h}$" /etc/hosts; then
    sed -i -E "s|^[0-9.]+[[:space:]]+${h}$|${ip} ${h}|" /etc/hosts
  else
    echo "${ip} ${h}" >> /etc/hosts
  fi
}

add_host docker.1panel.live 104.26.3.138
add_host dockerproxy.net 107.173.39.67

echo "== hosts =="
grep -E 'docker.1panel.live|dockerproxy.net' /etc/hosts || true

echo "== restart docker =="
systemctl restart docker
sleep 4

echo "== pull relay via 1panel =="
docker pull docker.1panel.live/moqdev/moq-relay 2>&1 | tail -10

echo "== images =="
docker images --format '{{.Repository}}:{{.Tag}}' | grep -i moq || true
