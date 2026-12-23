#!/usr/bin/env bash
# Use ping to calibrate each profile's actual loss rate and RTT for small UDP packets.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PUB=moq-pub
RELAY=moq-relay
IFACE=eth0

apply() {
  local p=$1
  case "$p" in
    clean)  "$HERE/netem_apply.sh" clear "$PUB" "$IFACE" >/dev/null 2>&1 ;;
    loss5)  "$HERE/netem_apply.sh" apply "$PUB" "$IFACE" 10mbit  50ms 10ms 0  5 25 70 0.1 >/dev/null ;;
    loss10) "$HERE/netem_apply.sh" apply "$PUB" "$IFACE" 10mbit  80ms 20ms 0 10 30 70 0.1 >/dev/null ;;
    loss20) "$HERE/netem_apply.sh" apply "$PUB" "$IFACE"  5mbit 120ms 30ms 0 20 40 60 0.1 >/dev/null ;;
    loss30) "$HERE/netem_apply.sh" apply "$PUB" "$IFACE"  2mbit 200ms 50ms 0 30 50 50 0.1 >/dev/null ;;
    bw2)    "$HERE/netem_apply.sh" apply "$PUB" "$IFACE"  2mbit 100ms 20ms 0 10 30 70 0.1 >/dev/null ;;
    bw5)    "$HERE/netem_apply.sh" apply "$PUB" "$IFACE"  5mbit  80ms 15ms 0 10 30 70 0.1 >/dev/null ;;
  esac
}

echo "profile,ping_loss_pct,ping_rtt_avg_ms"

for p in clean loss5 loss10 loss20 loss30 bw2 bw5; do
  apply "$p"
  sleep 1
  out=$(docker exec "$PUB" ping -i 0.05 -c 200 -W 1 "$RELAY" 2>&1 || true)
  loss=$(echo "$out" | grep -oE '[0-9.]+% packet loss' | head -1 | grep -oE '[0-9.]+' || true)
  rtt=$(echo "$out" | grep -oE 'rtt min/avg/max/mdev = [0-9.]+/[0-9.]+' | awk -F'[=/]' '{print $6}' || true)
  echo "$p,${loss:-NA},${rtt:-NA}"
  "$HERE/netem_apply.sh" clear "$PUB" "$IFACE" >/dev/null 2>&1
done
