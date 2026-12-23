#!/usr/bin/env bash
# Run one minimal chain with source-built moq + trace instrumentation to verify trace.jsonl.
# Optional: NETEM=1 applies loss10 on the origin egress.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MEDIA=/root/moq-testbed/media
DATA=/root/moq-testbed/data
BIN=/root/moq-testbed/bin
IMG=moq-testbed:latest
NET=moq-testbed_moqnet
IP=172.28.0.40
BCAST=cam1.hang
DUR="${DUR:-12}"

if [ "${SCHED:-0}" = "1" ]; then
  SCHED_ENV="-e MOQNET_SCHED=budget -e MOQNET_TRACK_BPS=${TRACK_BPS:-2000000} -e MOQNET_GOP=${GOP:-30}"
fi

mkdir -p "$DATA"
rm -f "$DATA/trace.jsonl" "$DATA/recv_trace.h264"

echo "== origin (source-built, trace enabled) =="
docker rm -f ff-tr moq-origin-tr >/dev/null 2>&1 || true
(
  timeout 35 docker run --rm --name ff-tr -i -v "$MEDIA:/media:ro" "$IMG" \
    ffmpeg -hide_banner -loglevel error -stream_loop -1 -re -i /media/test.mp4 \
      -c:v copy -bsf:v h264_mp4toannexb -f h264 - \
  | docker run --rm --name moq-origin-tr --network "$NET" --ip "$IP" -i \
      -v "$BIN:/opt/moq/bin:ro" -v "$DATA:/data" \
      -e MOQNET_TRACE_FILE=/data/trace.jsonl \
      ${SCHED_ENV:-} \
      "$IMG" /opt/moq/bin/moq --listen 0.0.0.0:4443 --listen-tls-generate localhost \
      --auth-public "" import --broadcast "$BCAST" --max-age "${MAX_AGE:-30s}" h264
) > "$DATA/trace-origin.log" 2>&1 &
sleep 4

if [ "${NETEM:-0}" = "1" ]; then
  "$HERE/netem_apply_ns.sh" apply moq-origin-tr eth0 10mbit 80ms 20ms 0 10 30 70 0.1 >/dev/null 2>&1 || true
  sleep 1
fi

echo "== subscriber (source-built) =="
timeout "$DUR" docker run --rm --network "$NET" \
  -v "$BIN:/opt/moq/bin:ro" "$IMG" \
  /opt/moq/bin/moq --connect "moqt://${IP}:4443" --connect-tls-insecure \
  export --broadcast "$BCAST" h264 --max-delay "${MAX_DELAY:-500ms}" > "$DATA/recv_trace.h264" 2> "$DATA/trace-sub.log"
echo "sub exit=$?"

docker rm -f ff-tr moq-origin-tr >/dev/null 2>&1 || true

echo
echo "== trace =="
if [ -s "$DATA/trace.jsonl" ]; then
  wc -l "$DATA/trace.jsonl"
  head -n 6 "$DATA/trace.jsonl"
  echo "forward=$(grep -c '"action":"forward"' "$DATA/trace.jsonl" || true)  drop=$(grep -c '"action":"drop"' "$DATA/trace.jsonl" || true)"
else
  echo "no trace.jsonl"
fi

echo
echo "== output =="
ls -l "$DATA/recv_trace.h264" 2>/dev/null || true
echo "--- origin log tail ---"
tail -n 6 "$DATA/trace-origin.log" 2>/dev/null || true
