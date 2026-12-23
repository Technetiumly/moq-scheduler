#!/usr/bin/env bash
set -uo pipefail
SRC=/root/moq-src
F=$SRC/rs/moq-net/src/lite/publisher.rs

echo "== Hole definition (search all) =="
grep -rn "enum Hole\|pub enum Hole" "$SRC/rs/moq-net/src" 2>/dev/null | head -5

echo
echo "== GroupServe struct (7060-7150) =="
sed -n '7060,7150p' "$F"

echo
echo "== poll_serve start (7346-7440) =="
sed -n '7346,7440p' "$F"

echo
echo "== drop recording (7740-7809) =="
sed -n '7740,7809p' "$F"
