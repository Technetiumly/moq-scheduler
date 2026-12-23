#!/usr/bin/env bash
set -uo pipefail
F=/root/moq-src/rs/moq-net/src/lite/publisher.rs

echo "== GroupServe::new call sites =="
grep -n "GroupServe::new" "$F"

echo
echo "== GroupServe::new body (7137-7260) =="
sed -n '7137,7260p' "$F"

echo
echo "== bandwidth/rtt/congestion hits in moq-net =="
grep -rn "bandwidth\|congestion\|rtt\|delivery_rate\|Delivery" /root/moq-src/rs/moq-net/src --include=*.rs 2>/dev/null | head -30
