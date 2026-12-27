#!/usr/bin/env bash
# Smoke/comparison test for kf_publisher / kf_subscriber (libquicr, direct, no relay).
# PROFILE=clean|loss10|loss20|bw1|bw2 inserts moq-shaper between subscriber and publisher.
set -uo pipefail
DIR=/root/kf-test
BIN=/root/kf-moq/build
H264=/root/moq-testbed/media/test.h264
SHAPER=/root/moq-testbed/bin/moq-shaper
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

if [ ! -f cert.pem ]; then
  openssl req -x509 -newkey rsa:2048 -nodes -keyout key.pem -out cert.pem -days 30 \
    -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" >/dev/null 2>&1
fi

rm -f recv.h264 frames.csv objects.csv pub_trace.csv pub.log sub.log shaper.log latency.json

pkill -f '/root/kf-moq/build/kf_publisher' 2>/dev/null || true
pkill -f '/root/kf-moq/build/kf_subscriber' 2>/dev/null || true
pkill -f "moq-shaper --listen 127.0.0.1:${SHAPER_PORT}" 2>/dev/null || true
sleep 0.5

"$BIN/kf_publisher" --h264 "$H264" --cert cert.pem --key key.pem --port 33435 \
  --mode "$MODE" --ns "$TRACK_NS" --name "$TRACK_NAME" --trace pub_trace.csv \
  --duration $((DUR + 5)) ${MODE_ARGS:-} > pub.log 2>&1 &
PUB=$!
for _ in $(seq 1 50); do
  ss -lun 2>/dev/null | grep -q ':33435 ' && break
  sleep 0.1
done
sleep 1

URI=moqt://127.0.0.1:33435
SH=""
if [ -n "$SHAPER_ARGS" ]; then
  # shellcheck disable=SC2086
  "$SHAPER" --listen "127.0.0.1:${SHAPER_PORT}" --target "127.0.0.1:33435" \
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
wait "$PUB" 2>/dev/null || true
[ -n "$SH" ] && wait "$SH" 2>/dev/null || true
sleep 0.5

echo "mode=$MODE profile=$PROFILE sub_rc=$SUB_RC"
ls -l recv.h264 frames.csv objects.csv pub_trace.csv 2>/dev/null
echo "--- pub.log ---"; tail -n 4 pub.log
echo "--- sub.log ---"; tail -n 4 sub.log
if [ -s shaper.log ]; then echo "--- shaper.log ---"; tail -n 2 shaper.log; fi
