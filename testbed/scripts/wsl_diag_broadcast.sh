#!/usr/bin/env bash
set -uo pipefail

MEDIA=/root/moq-testbed/media
DATA=/root/moq-testbed/data
IMG=docker.1panel.live/moqdev/moq:latest
TESTBED=moq-testbed:latest
NET=moq-testbed_moqnet
IP=172.28.0.40

mkdir -p "$DATA"

echo "== Start origin (looping stream 60s) =="
docker rm -f moq-origin >/dev/null 2>&1 || true
(
  timeout 60 docker run --rm -i -v "$MEDIA:/media:ro" "$TESTBED" \
    ffmpeg -hide_banner -loglevel error -stream_loop -1 -re -i /media/test.mp4 \
      -c:v copy -bsf:v h264_mp4toannexb -f h264 - \
  | docker run --rm --name moq-origin --network "$NET" --ip "$IP" -i \
      "$IMG" --listen 0.0.0.0:4443 --listen-tls-generate localhost \
      --auth-public anon \
      import --broadcast anon/cam1.hang h264
) > "$DATA/origin.log" 2>&1 &
sleep 5

echo "== announced =="
timeout 10 docker run --rm --network "$NET" "$IMG" \
  --connect "moqt://${IP}:4443/anon" --connect-tls-insecure \
  announced --json 2>&1 | head -15

echo
echo "== export: anon/cam1.hang =="
timeout 8 docker run --rm --network "$NET" "$IMG" \
  --connect "moqt://${IP}:4443/anon" --connect-tls-insecure \
  export --broadcast anon/cam1.hang h264 > "$DATA/recv1.h264" 2>"$DATA/sub1.log"
echo "exit=$? size=$(stat -c%s "$DATA/recv1.h264" 2>/dev/null || echo 0)"
tail -n 4 "$DATA/sub1.log" 2>/dev/null || true

echo
echo "== export: cam1.hang =="
timeout 8 docker run --rm --network "$NET" "$IMG" \
  --connect "moqt://${IP}:4443/anon" --connect-tls-insecure \
  export --broadcast cam1.hang h264 > "$DATA/recv2.h264" 2>"$DATA/sub2.log"
echo "exit=$? size=$(stat -c%s "$DATA/recv2.h264" 2>/dev/null || echo 0)"
tail -n 4 "$DATA/sub2.log" 2>/dev/null || true

docker rm -f moq-origin >/dev/null 2>&1 || true
pkill -f 'ffmpeg.*test.mp4' 2>/dev/null || true
