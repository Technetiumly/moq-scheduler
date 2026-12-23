#!/usr/bin/env bash
set -uo pipefail
SRC=/root/moq-src

echo "== moq-relay files =="
find "$SRC/rs/moq-relay/src" -type f 2>/dev/null | sort

echo
echo "== moq-net files =="
find "$SRC/rs/moq-net/src" -type f 2>/dev/null | sort | head -80

echo
echo "== priority hits =="
grep -rn "priority" "$SRC/rs/moq-relay/src" "$SRC/rs/moq-net/src" --include=*.rs 2>/dev/null | head -40

echo
echo "== drop hits =="
grep -rn "fn drop\|\.drop\|drop(" "$SRC/rs/moq-relay/src" "$SRC/rs/moq-net/src" --include=*.rs 2>/dev/null | head -40
