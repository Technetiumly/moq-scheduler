#!/usr/bin/env bash
set -uo pipefail

echo "== Toolchain =="
for t in git cargo rustc cc gcc pkg-config cmake ffmpeg; do
  printf "%-12s %s\n" "$t" "$(command -v "$t" || echo MISSING)"
done
echo
git --version 2>/dev/null || true
cargo --version 2>/dev/null || true
rustc --version 2>/dev/null || true

echo
echo "== Network =="
for u in \
  https://github.com \
  https://crates.io \
  https://index.crates.io \
  https://static.rust-lang.org \
  https://moq.sh \
  https://apt.moq.dev
do
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 "$u" 2>/dev/null || true)
  echo "${code:-000}  $u"
done
