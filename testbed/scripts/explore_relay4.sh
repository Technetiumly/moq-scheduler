#!/usr/bin/env bash
set -uo pipefail
SRC=/root/moq-src

echo "== relay imports moq_net =="
grep -n "use moq_net" "$SRC/rs/moq-relay/src/relay.rs" "$SRC/rs/moq-relay/src/cluster.rs" "$SRC/rs/moq-relay/src/session.rs" 2>/dev/null | head -30

echo
echo "== publisher.rs: serve/drop/skip =="
grep -n "fn serve\|serve_group\|max_age\|max-age\|expire\|stale\|skip\|drop\|forward" "$SRC/rs/moq-net/src/lite/publisher.rs" 2>/dev/null | head -70

echo
echo "== publisher.rs: priority/subgroup =="
grep -n "priority\|subgroup\|Subgroup" "$SRC/rs/moq-net/src/lite/publisher.rs" 2>/dev/null | head -50
