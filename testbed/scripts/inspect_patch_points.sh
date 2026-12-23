#!/usr/bin/env bash
set -uo pipefail
SRC=/root/moq-src

echo "== GroupContext struct =="
grep -n "struct GroupContext" "$SRC/rs/moq-net/src/lite/publisher.rs"
sed -n '4040,4070p' "$SRC/rs/moq-net/src/lite/publisher.rs"

echo
echo "== Policy struct =="
grep -rn "pub struct Policy" "$SRC/rs/moq-net/src" | head -3
grep -rn -A8 "pub struct Policy" "$SRC/rs/moq-net/src/lite" 2>/dev/null | head -20

echo
echo "== lib.rs mods =="
grep -n "^pub mod\|^mod \|^pub(crate) mod" "$SRC/rs/moq-net/src/lib.rs" | head -40
