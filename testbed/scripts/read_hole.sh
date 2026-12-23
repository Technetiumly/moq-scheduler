#!/usr/bin/env bash
set -uo pipefail
SRC=/root/moq-src
F=$SRC/rs/moq-net/src/lite/publisher.rs

echo "== hole.rs =="
sed -n '1,120p' "$SRC/rs/moq-net/src/model/track/hole.rs"

echo
echo "== outcomes.whole calls =="
grep -n "outcomes\.whole\|\.whole(" "$F" | head -20

echo
echo "== GroupState::Closed transitions =="
grep -n "GroupState::Closed" "$F" | head -20
