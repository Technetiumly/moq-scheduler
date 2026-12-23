#!/usr/bin/env bash
# Run as root inside WSL2 (Ubuntu): install native Docker Engine + compose v2.
# Does not depend on Docker Desktop.
set -euo pipefail

echo "==> apt update"
apt-get update -qq

echo "==> Install docker.io / compose"
apt-get install -y docker.io
if ! docker compose version >/dev/null 2>&1; then
  apt-get install -y docker-compose-v2 || apt-get install -y docker-compose || true
fi

echo "==> Enable docker"
systemctl enable --now docker
systemctl --no-pager --full status docker | head -n 5 || true

echo "==> User group / sysctl"
usermod -aG docker tech 2>/dev/null || true
cat >/etc/sysctl.d/99-moq.conf <<'EOF'
net.core.rmem_max = 26214400
net.core.wmem_max = 26214400
net.core.rmem_default = 2621440
net.core.wmem_default = 2621440
EOF
sysctl --system >/dev/null

echo "==> Verify"
echo "docker: $(command -v docker || echo NONE)"
docker --version || true
echo "compose:"
docker compose version || true
tc -V
sysctl net.core.rmem_max
