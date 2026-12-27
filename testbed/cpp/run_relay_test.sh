#!/usr/bin/env bash
# Relay-mode test: kf_publisher -> LAPS relay -> [moq-shaper] -> kf_subscriber.
set -uo pipefail
DIR=/root/kf-test-relay
BIN=/root/kf-moq/build
H264=/root/moq-testbed/media/test.h264
SHAPER=/root/moq-testbed/bin/moq-shaper
RELAY=/root/laps/build/src/lapsRelay
RELAY_CERT=/root/laps/build/src/server-cert.pem
RELAY_KEY=/root/laps/build/src/server-key.pem
RELAY_PORT=33435
SHAPER_PORT=33436
MODE="${MODE:-fifo}"
PROFILE="${PROFILE:-clean}"
DUR="${DUR:-10}"
SEED="${SEED:-1}"
TRACK_NS="${TRACK_NS:-test}"
TRACK_NAME="${TRACK_NAME:-video}"
MODE_ARGS=""
if [ "$MODE" != "fifo" ]; then MODE_ARGS="${EXTRA_ARGS:-}"; fi

case "$PROFILE" in
  clean)  SHAPER_ARGS="" ;;
  loss10) SHAPER_ARGS="--delay 40ms --jitter 10ms --loss 0.10 --reorder 0.02" ;;
  loss20) SHAPER_ARGS="--delay 60ms --jitter 15ms --loss 0.20 --reorder 0.03" ;;
  bw1)    SHAPER_ARGS="--rate 1000000 --delay 50ms --jitter 10ms --loss 0.01 --reorder 0.01" ;;
  bw2)    SHAPER_ARGS="--rate 2000000 --delay 50ms --jitter 10ms --loss 0.01 --reorder 0.01" ;;
  *) echo "unknown PROFILE=$PROFILE" >&2; exit 2 ;;
esac

mkdir -p "$DIR"
cd "$DIR"

rm -f recv.h264 frames.csv objects.csv pub_trace.csv pub.log sub.log shaper.log relay.log latency.json

pkill -f '/root/kf-moq/build/kf_publisher' 2>/dev/null || true
pkill -f '/root/kf-moq/build/kf_subscriber' 2>/dev/null || true
pkill -f "moq-shaper --listen 127.0.0.1:${SHAPER_PORT}" 2>/dev/null || true
pkill -f '/root/laps/build/src/lapsRelay' 2>/dev/null || true
sleep 0.5

if [ -z "${RELAY_TTL_POLICY:-}" ]; then
  if [ "$MODE" = "fifo" ]; then RELAY_TTL_POLICY=0; else RELAY_TTL_POLICY=1; fi
fi

LAPS_RELAY_TTL_POLICY="$RELAY_TTL_POLICY" "$RELAY" --bind_ip 127.0.0.1 --port "$RELAY_PORT" \
  --cert "$RELAY_CERT" --key "$RELAY_KEY" ${RELAY_ARGS:-} > relay.log 2>&1 &
RELAY_PID=$!
for _ in $(seq 1 80); do
  ss -lun 2>/dev/null | grep -q ":${RELAY_PORT} " && break
  sleep 0.1
done
sleep 0.5

"$BIN/kf_publisher" --h264 "$H264" --relay "moqt://127.0.0.1:${RELAY_PORT}" \
  --mode "$MODE" --ns "$TRACK_NS" --name "$TRACK_NAME" --trace pub_trace.csv \
  --duration $((DUR + 5)) ${MODE_ARGS:-} > pub.log 2>&1 &
PUB=$!
sleep 1

URI="moqt://127.0.0.1:${RELAY_PORT}"
SH=""
if [ -n "$SHAPER_ARGS" ]; then
  # shellcheck disable=SC2086
  "$SHAPER" --listen "127.0.0.1:${SHAPER_PORT}" --target "127.0.0.1:${RELAY_PORT}" \
    $SHAPER_ARGS --seed "$SEED" > shaper.log 2>&1 &
  SH=$!
  for _ in $(seq 1 50); do
    ss -lun 2>/dev/null | grep -q ":${SHAPER_PORT} " && break
    sleep 0.1
  done
  sleep 0.3
  URI="moqt://127.0.0.1:${SHAPER_PORT}"
fi

"$BIN/kf_subscriber" --uri "$URI" --ns "$TRACK_NS" --name "$TRACK_NAME" \
  --out recv.h264 --frames frames.csv --objects objects.csv --duration "$DUR" > sub.log 2>&1
SUB_RC=$?

kill "$PUB" 2>/dev/null || true
[ -n "$SH" ] && kill "$SH" 2>/dev/null || true
kill "$RELAY_PID" 2>/dev/null || true
wait "$PUB" 2>/dev/null || true
[ -n "$SH" ] && wait "$SH" 2>/dev/null || true
wait "$RELAY_PID" 2>/dev/null || true
sleep 0.5

echo "mode=$MODE profile=$PROFILE sub_rc=$SUB_RC"
ls -l recv.h264 frames.csv objects.csv pub_trace.csv 2>/dev/null
echo "--- pub.log ---"; tail -n 6 pub.log
echo "--- sub.log ---"; tail -n 6 sub.log
echo "--- relay.log ---"; tail -n 6 relay.log
if [ -s shaper.log ]; then echo "--- shaper.log ---"; tail -n 2 shaper.log; fi
