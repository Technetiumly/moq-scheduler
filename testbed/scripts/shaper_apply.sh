#!/usr/bin/env bash
# Use moq-shaper from moq-dev/moq inside the shaper container as a userspace UDP impairment proxy.
# Compared with netem: no NET_ADMIN required, no host network changes, reproducible seed, cross-platform.
#
# Topology: pub --(UDP 4444)--> shaper --(UDP 4443)--> relay
#      Publisher URL must point to the shaper (e.g. moqt://172.28.0.15:4444).
set -euo pipefail

CONT="${CONT:-moq-shaper}"
BIN="${BIN:-/opt/moq/bin/moq-shaper}"
LISTEN="${LISTEN:-0.0.0.0:4444}"
TARGET="${TARGET:-172.28.0.20:4443}"

usage() {
  cat <<'EOF'
Usage:
  shaper_apply.sh apply <rate_bps> <delay> <jitter> <loss> <reorder> <seed>
  shaper_apply.sh clear

Arguments:
  rate     bandwidth cap in bps (e.g. 10000000 = 10Mbps)
  delay    one-way base delay (e.g. 50ms)
  jitter   jitter (e.g. 10ms)
  loss     loss probability 0~1 (e.g. 0.05)
  reorder  reorder probability 0~1 (e.g. 0.02)
  seed     random seed for reproducibility (e.g. 1)

Example:
  shaper_apply.sh apply 10000000 50ms 10ms 0.05 0.02 1
  shaper_apply.sh clear
EOF
}

[[ $# -ge 1 ]] || { usage; exit 2; }

case "$1" in
  apply)
    [[ $# -eq 7 ]] || { usage; exit 2; }
    rate=$2; delay=$3; jitter=$4; loss=$5; reorder=$6; seed=$7

    docker exec "$CONT" pkill -f moq-shaper 2>/dev/null || true
    sleep 1
    docker exec -d "$CONT" "$BIN" \
      --listen "$LISTEN" --target "$TARGET" \
      --delay "$delay" --jitter "$jitter" \
      --loss "$loss" --reorder "$reorder" \
      --rate "$rate" --seed "$seed"

    sleep 1
    if docker exec "$CONT" pgrep -af moq-shaper >/dev/null 2>&1; then
      docker exec "$CONT" pgrep -af moq-shaper
    else
      echo "moq-shaper failed to start (confirm bin/moq-shaper is present and executable)" >&2
      exit 1
    fi
    ;;

  clear)
    docker exec "$CONT" pkill -f moq-shaper 2>/dev/null || true
    echo "shaper cleared"
    ;;

  *)
    usage; exit 2
    ;;
esac
