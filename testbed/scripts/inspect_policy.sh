#!/usr/bin/env bash
set -uo pipefail
SRC=/root/moq-src

echo "== Policy search =="
grep -rn "struct Policy\|type Policy\|pub use.*Policy" "$SRC/rs/moq-net/src" 2>/dev/null | head -10

echo
echo "== GroupContext constructions =="
grep -n "GroupContext {" "$SRC/rs/moq-net/src/lite/publisher.rs"

echo
echo "== policy.priority uses =="
grep -n "policy\.priority\|struct Policy" "$SRC/rs/moq-net/src/lite/publisher.rs" | head -10
