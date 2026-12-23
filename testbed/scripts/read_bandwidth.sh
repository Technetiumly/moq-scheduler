#!/usr/bin/env bash
set -uo pipefail
SRC=/root/moq-src

echo "== bandwidth module files =="
find "$SRC/rs/moq-net/src" -maxdepth 2 -name 'bandwidth*' | sort

echo
echo "== bandwidth module head =="
f=$(find "$SRC/rs/moq-net/src" -maxdepth 2 -name 'bandwidth.rs' -o -maxdepth 2 -name 'bandwidth/mod.rs' | head -1)
echo "file=$f"
sed -n '1,140p' "$f"

echo
echo "== publisher peer_target context (320-360) =="
sed -n '320,360p' "$SRC/rs/moq-net/src/lite/publisher.rs"

echo
echo "== publisher bandwidth usage =="
grep -n "peer_target\|send_bandwidth\|bandwidth::\|Rate" "$SRC/rs/moq-net/src/lite/publisher.rs" | head -40
