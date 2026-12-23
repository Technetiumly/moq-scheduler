#!/usr/bin/env bash
set -uo pipefail
SRC=/root/moq-src

echo "== line counts =="
wc -l \
  "$SRC/rs/moq-relay/src/relay.rs" \
  "$SRC/rs/moq-relay/src/session.rs" \
  "$SRC/rs/moq-net/src/lite/priority.rs" \
  "$SRC/rs/moq-net/src/lite/publisher.rs" \
  "$SRC/rs/moq-net/src/lite/subscriber.rs" \
  "$SRC/rs/moq-net/src/lite/track.rs" \
  "$SRC/rs/moq-net/src/lite/group.rs" 2>/dev/null

echo
echo "== priority.rs =="
cat "$SRC/rs/moq-net/src/lite/priority.rs" 2>/dev/null | head -120

echo
echo "== relay.rs fn/forward =="
grep -n "fn \|forward\|serve\|origin" "$SRC/rs/moq-relay/src/relay.rs" 2>/dev/null | head -60
