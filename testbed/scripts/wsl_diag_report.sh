#!/usr/bin/env bash
set -uo pipefail

MEDIA=/root/moq-testbed/media
DATA=/root/moq-testbed/data
IMG=docker.1panel.live/moqdev/moq:latest
TESTBED=moq-testbed:latest
NET=moq-testbed_moqnet
IP=172.28.0.40

mkdir -p "$DATA"

echo "== origin with --report =="
docker rm -f ff-rep moq-origin-rep >/dev/null 2>&1 || true
(
  timeout 40 docker run --rm --name ff-rep -i -v "$MEDIA:/media:ro" "$TESTBED" \
    ffmpeg -hide_banner -loglevel error -stream_loop -1 -re -i /media/test.mp4 \
      -c:v copy -bsf:v h264_mp4toannexb -f h264 - \
  | docker run --rm --name moq-origin-rep --network "$NET" --ip "$IP" -i \
      "$IMG" --listen 0.0.0.0:4443 --listen-tls-generate localhost \
      --auth-public "" \
      import --broadcast cam1.hang --report h264
) > "$DATA/report-origin.log" 2>&1 &
sleep 5

echo "== export report =="
timeout 12 docker run --rm --network "$NET" "$IMG" \
  --connect "moqt://${IP}:4443" --connect-tls-insecure \
  export --broadcast cam1.hang report \
  > "$DATA/report.jsonl" 2> "$DATA/report-sub.log"

echo "exit=$?"
echo "--- report.jsonl ---"
head -n 12 "$DATA/report.jsonl" 2>/dev/null || true
echo "--- sub.log ---"
tail -n 8 "$DATA/report-sub.log" 2>/dev/null || true

docker rm -f ff-rep moq-origin-rep >/dev/null 2>&1 || true
