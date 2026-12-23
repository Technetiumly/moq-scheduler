#!/usr/bin/env bash
# Install Rust (minimal profile) as root inside WSL Ubuntu.
set -euo pipefail

export RUSTUP_HOME=/root/.rustup
export CARGO_HOME=/root/.cargo

if [ -x /root/.cargo/bin/cargo ]; then
  echo "==> Already installed"
  /root/.cargo/bin/cargo --version
  exit 0
fi

echo "==> Build dependencies"
apt-get update -qq
apt-get install -y --no-install-recommends \
  build-essential pkg-config cmake curl ca-certificates

echo "==> Download rustup-init"
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs -o /tmp/rustup-init.sh

echo "==> Install stable (minimal)"
sh /tmp/rustup-init.sh -y --profile minimal --default-toolchain stable

. "$CARGO_HOME/env"
echo "==> Versions"
rustc --version
cargo --version
