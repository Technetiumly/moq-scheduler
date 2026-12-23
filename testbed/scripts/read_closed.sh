#!/usr/bin/env bash
set -uo pipefail
F=/root/moq-src/rs/moq-net/src/lite/publisher.rs

echo "== whole/closed region (7520-7720) =="
sed -n '7520,7720p' "$F"

echo
echo "== Subscription struct =="
grep -n "struct Subscription" "$F" | head -5
