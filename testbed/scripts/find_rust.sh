#!/usr/bin/env bash
set -uo pipefail
echo "== id =="
id -un 2>/dev/null || true
echo "HOME=$HOME"
echo
echo "== command -v =="
for t in cargo rustc rustup; do printf "%-8s %s\n" "$t" "$(command -v "$t" || echo MISSING)"; done
echo
echo "== ~/.cargo/bin =="
ls -la "$HOME/.cargo/bin" 2>/dev/null || echo "no ~/.cargo/bin"
echo
echo "== versions =="
cargo --version 2>/dev/null || true
rustc --version 2>/dev/null || true
rustup --version 2>/dev/null || true
echo
echo "== Other possible locations =="
ls -d /home/*/.cargo/bin /root/.cargo/bin /usr/local/cargo/bin /opt/rust*/bin 2>/dev/null || true
