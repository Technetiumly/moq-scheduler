#!/usr/bin/env bash
# Run one trial: start publisher + subscriber for DUR seconds, then collect relay trace and received file.
#
# Required env vars:
#   PUB_CMD  publisher command (run inside pub container)
#   SUB_CMD  subscriber command (run inside sub container)
# Optional:
#   PUB / SUB / RELAY  container names, default moq-pub / moq-sub1 / moq-relay
#   OUT_FILE           subscriber output file, default /data/recv.h264
set -euo pipefail

run="${1:?usage: trial.sh <run_dir> [duration_sec]}"
dur="${2:-300}"

: "${PUB:=moq-pub}"
: "${SUB:=moq-sub1}"
: "${RELAY:=moq-relay}"
: "${OUT_FILE:=/data/recv.h264}"
: "${PUB_CMD:?PUB_CMD must be set (publisher command)}"
: "${SUB_CMD:?SUB_CMD must be set (subscriber command)}"

mkdir -p "$run"
ts() { date -u +%FT%TZ; }

echo "$(ts) trial_start run=$run dur=$dur pub=$PUB sub=$SUB" >> "$run/timeline.log"

# Clear previous trace
docker exec "$RELAY" sh -c ': > /data/trace.jsonl' 2>/dev/null || true
docker exec "$SUB"   sh -c ": > $OUT_FILE"          2>/dev/null || true

# Run both concurrently for dur seconds; timeout sends INT to finish
docker exec "$PUB" timeout --signal=INT "$dur" sh -c "$PUB_CMD" \
  >"$run/pub.log" 2>&1 &
p_pub=$!

docker exec "$SUB" timeout --signal=INT "$dur" sh -c "$SUB_CMD" \
  >"$run/sub.log" 2>&1 &
p_sub=$!

wait "$p_pub" || true
wait "$p_sub" || true

# Collect artifacts
docker cp "$RELAY:/data/trace.jsonl" "$run/trace.jsonl" 2>/dev/null || true
docker cp "$SUB:$OUT_FILE"           "$run/recv.bin"    2>/dev/null || touch "$run/recv.bin"

echo "$(ts) trial_end" >> "$run/timeline.log"
echo "artifacts -> $run"
