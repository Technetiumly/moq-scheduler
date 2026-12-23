#!/usr/bin/env bash
# One-time Linux host setup (Ubuntu/Debian). Requires sudo.
# Idempotent: already installed/configured parts are skipped.
set -euo pipefail

SUDO=""
if [[ $EUID -ne 0 ]]; then SUDO="sudo"; fi

echo "==> Docker Engine"
if ! command -v docker >/dev/null 2>&1; then
  # apt mirrors are more reliable than get.docker.com on Chinese networks
  $SUDO apt-get update
  $SUDO apt-get install -y docker.io
fi
if ! docker compose version >/dev/null 2>&1; then
  $SUDO apt-get install -y docker-compose-v2 || true
fi
$SUDO systemctl enable --now docker
if [[ -n "$SUDO" ]]; then
  $SUDO usermod -aG docker "$USER" || true
fi

echo "==> iproute2 (tc/netem)"
if ! command -v tc >/dev/null 2>&1; then
  $SUDO apt-get update
  $SUDO apt-get install -y iproute2
fi

echo "==> UDP buffers (high-bitrate QUIC)"
$SUDO tee /etc/sysctl.d/99-moq.conf >/dev/null <<'EOF'
net.core.rmem_max = 26214400
net.core.wmem_max = 26214400
net.core.rmem_default = 2621440
net.core.wmem_default = 2621440
EOF
$SUDO sysctl --system >/dev/null

echo "==> Verification"
docker --version
tc -V
sysctl net.core.rmem_max

echo
echo "Done. If you just joined the docker group, re-login and then run:"
echo "  cd testbed && docker compose up -d --build"
