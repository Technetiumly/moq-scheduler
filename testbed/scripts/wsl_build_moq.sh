#!/usr/bin/env bash
# Build moq-cli / moq-relay / moq-shaper (release).
set -euo pipefail

export CARGO_HOME=/root/.cargo
export RUSTUP_HOME=/root/.rustup
. "$CARGO_HOME/env"

cd /root/moq-src

echo "== cargo =="
cargo --version
rustc --version

echo "== build =="
cargo build --release -p moq-cli -p moq-relay -p moq-shaper

echo "== artifacts =="
ls -lh target/release/moq target/release/moq-relay target/release/moq-shaper
