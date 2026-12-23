#!/usr/bin/env bash
set -uo pipefail
F=/root/moq-src/rs/moq-net/src/lite/publisher.rs

echo "== GroupDrop/Hole definitions =="
grep -n "GroupDrop\|enum Hole\|struct Hole\|struct Dropped\|fn serve_group" "$F" | head -30

echo
echo "== serve_group region =="
sed -n '4070,4340p' "$F"
