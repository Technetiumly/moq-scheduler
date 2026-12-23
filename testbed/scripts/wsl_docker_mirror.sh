#!/usr/bin/env bash
# Configure Docker registry mirrors (WSL / networks in China) and pre-pull ubuntu:24.04 locally.
set -euo pipefail

MIRROR="${MIRROR:-docker.m.daocloud.io}"

mkdir -p /etc/docker
cp -a /etc/docker/daemon.json /etc/docker/daemon.json.bak 2>/dev/null || true

cat >/etc/docker/daemon.json <<'EOF'
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://docker.1ms.run",
    "https://docker.xuanyuan.me"
  ]
}
EOF

echo "==> restart docker"
systemctl restart docker
sleep 3
docker info 2>/dev/null | grep -A4 'Registry Mirrors' || true

echo "==> pull via $MIRROR"
docker pull "$MIRROR/library/ubuntu:24.04"
docker tag "$MIRROR/library/ubuntu:24.04" ubuntu:24.04

echo "==> local images"
docker images --format '{{.Repository}}:{{.Tag}}  {{.Size}}'
