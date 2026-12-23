#!/usr/bin/env bash
# No MoQ binaries required: use ping + iperf3 to verify netem actually takes effect.
# Prerequisite: docker compose up -d has completed.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
PUB="${PUB:-moq-pub}"
RELAY="${RELAY:-moq-relay}"
IFACE="${IFACE:-eth0}"

echo "== Container status =="
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Networks}}' | grep -E 'moq-|NAMES' || true

echo
echo "== Start iperf3 server (relay) =="
docker exec "$RELAY" pkill -f 'iperf3 -s' 2>/dev/null || true
docker exec -d "$RELAY" iperf3 -s
sleep 1

echo
echo "== Baseline (no netem): ping =="
"$HERE/netem_apply.sh" clear "$PUB" "$IFACE" >/dev/null 2>&1 || true
sleep 1
docker exec "$PUB" ping -c 5 "$RELAY" 2>&1 | tail -n 3

echo
echo "== Apply netem: 5mbit / 100ms±20ms / gemodel 10% 30% 70% 0.1% =="
"$HERE/netem_apply.sh" apply "$PUB" "$IFACE" 5mbit 100ms 20ms 0 10 30 70 0.1

echo
echo "== ping through netem (expect RTT ~200ms and some loss) =="
docker exec "$PUB" ping -c 8 "$RELAY" 2>&1 | tail -n 4

echo
echo "== UDP throughput: send 20M, expect throttled to ~5mbit =="
docker exec "$PUB" iperf3 -c "$RELAY" -u -b 20M -t 8 2>&1 | tail -n 5

echo
echo "== tc stats (expect drops/backlog) =="
docker exec "$PUB" tc -s qdisc show dev "$IFACE" | head -n 20

echo
echo "== Cleanup =="
"$HERE/netem_apply.sh" clear "$PUB" "$IFACE"
