#!/usr/bin/env bash
set -uo pipefail
cd /root/moq-src

for p in moq-cli moq-relay moq-shaper; do
  echo "================ $p ================"
  if [ -f "rs/$p/Cargo.toml" ]; then
    sed -n '1,30p' "rs/$p/Cargo.toml"
    echo "---- bin ----"
    grep -n -A3 '^\[\[bin\]\]' "rs/$p/Cargo.toml" || echo "(no explicit [[bin]])"
  else
    echo "MISSING rs/$p/Cargo.toml"
  fi
  echo
done
