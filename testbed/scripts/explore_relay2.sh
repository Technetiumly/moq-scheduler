#!/usr/bin/env bash
set -uo pipefail
SRC=/root/moq-src

echo "== lite files =="
find "$SRC/rs/moq-net/src/lite" -type f 2>/dev/null | sort

echo
echo "== priority hits =="
grep -rn "priority" "$SRC/rs/moq-relay/src" "$SRC/rs/moq-net/src" --include=*.rs 2>/dev/null | head -50

echo
echo "== drop hits =="
grep -rn "drop" "$SRC/rs/moq-relay/src" "$SRC/rs/moq-net/src" --include=*.rs 2>/dev/null | head -50

echo
echo "== relay.rs size/lines =="
wc -l "$SRC/rs/moq-relay/src/relay.rs" "$SRC/rs/moq-relay/src/session.rs" "$SRC/rs/moq-relay/src/cache.rs" 2>/dev/null
