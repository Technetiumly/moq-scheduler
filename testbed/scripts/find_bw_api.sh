#!/usr/bin/env bash
set -uo pipefail
SRC=/root/moq-src

echo "== moq-net public stats/rtt/bandwidth =="
grep -rn "pub fn .*rtt\|pub fn .*bandwidth\|pub fn .*stats\|pub fn .*delivery\|pub struct Stats\|pub struct.*Bandwidth" \
  "$SRC/rs/moq-net/src" --include=*.rs 2>/dev/null | grep -v "/tests" | head -40

echo
echo "== moq-net files named stats/transport =="
find "$SRC/rs/moq-net/src" -maxdepth 2 -name '*stats*' -o -maxdepth 2 -name '*transport*' 2>/dev/null | head -20

echo
echo "== transport stats methods =="
grep -rn "fn stats\|fn rtt\|fn bandwidth\|fn delivery\|fn cwnd" "$SRC/rs/moq-net/src/transport" "$SRC/rs/moq-net/src/stats.rs" 2>/dev/null | head -40

echo
echo "== kuic public delivery/rtt APIs =="
grep -rn "pub fn.*rtt\|pub fn.*bandwidth\|pub fn.*delivery\|pub fn.*stats\|pub struct Delivery" "$SRC/rs/kuic/src" --include=*.rs 2>/dev/null | head -30
