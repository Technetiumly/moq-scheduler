#!/usr/bin/env bash
set -euo pipefail
export CARGO_HOME=/root/.cargo
export RUSTUP_HOME=/root/.rustup
. "$CARGO_HOME/env"

DST=/root/moq-src
if [ -d "$DST/.git" ]; then
  cd "$DST"
  git fetch --depth 1 origin || true
  git reset --hard origin/HEAD 2>/dev/null || true
else
  git clone --depth 1 https://github.com/moq-dev/moq "$DST"
  cd "$DST"
fi

echo "== HEAD =="
git log -1 --oneline
echo
echo "== rust-version =="
grep -m1 'rust-version' Cargo.toml || echo "(none)"
echo
echo "== workspace members =="
sed -n '/members *= *\[/,/\]/p' Cargo.toml | head -80
echo
echo "== package names =="
grep -H '^name' rs/*/Cargo.toml 2>/dev/null | sed 's|/Cargo.toml:name *= *|  |' | head -60
