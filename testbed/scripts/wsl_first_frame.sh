#!/usr/bin/env bash
# Use the pulled moq image to self-host relay/origin and get the first import -> export frame through.
# Key points:
#   1) ffmpeg -re feeds the stream at real-time rate (otherwise import reads it all instantly and the subscriber receives no frames)
#   2) --auth-public anon + broadcast path anon/cam1.hang + client URL /anon
set -uo pipefail

MEDIA=/root/moq-testbed/media
DATA=/root/moq-testbed/data
IMG=docker.1panel.live/moqdev/moq:latest
FF=docker.1panel.live/moqdev/moq:latest
TESTBED=moq-testbed:latest
NET=moq-testbed_moqnet
ORIGIN_IP=172.28.0.40
BCAST=cam1.hang

mkdir -p "$MEDIA" "$DATA"

echo "== 1) Generate test video (skip if already present) =="
if [ ! -s "$MEDIA/test.mp4" ]; then
  docker run --rm -v "$MEDIA:/media" "$TESTBED" \
    ffmpeg -hide_banner -loglevel error -y \
    -f lavfi -i testsrc2=size=640x360:rate=30 -t 20 \
    -c:v libx264 -preset ultrafast -tune zerolatency -g 30 \
    -x264-params slices=1:aud=1 \
    -f mp4 -movflags frag_keyframe+empty_moov+default_base_moof \
    /media/test.mp4
fi
ls -lh "$MEDIA/test.mp4"

echo
echo "== 2) origin: ffmpeg -re | moq import h264 =="
docker rm -f moq-origin >/dev/null 2>&1 || true

(
  timeout 45 docker run --rm -i -v "$MEDIA:/media:ro" "$TESTBED" \
    ffmpeg -hide_banner -loglevel error -stream_loop -1 -re -i /media/test.mp4 \
      -c:v copy -bsf:v h264_mp4toannexb -f h264 - \
  | docker run --rm --name moq-origin --network "$NET" --ip "$ORIGIN_IP" -i \
      "$IMG" --listen 0.0.0.0:4443 --listen-tls-generate localhost \
      --auth-public "" \
      import --broadcast "$BCAST" h264
) > "$DATA/origin.log" 2>&1 &
OPID=$!

sleep 4

echo
echo "== 3) Subscribe =="
timeout 20 docker run --rm --network "$NET" "$IMG" \
  --connect "moqt://${ORIGIN_IP}:4443" --connect-tls-insecure \
  export --broadcast "$BCAST" h264 \
  > "$DATA/recv.h264" 2> "$DATA/sub.log"
echo "sub exit=$?"

wait "$OPID" 2>/dev/null || true
docker rm -f moq-origin >/dev/null 2>&1 || true

echo
echo "== 4) Results =="
ls -lh "$DATA/recv.h264" 2>/dev/null || echo "no recv.h264"
echo "--- sub.log ---"
tail -n 15 "$DATA/sub.log" 2>/dev/null || true
echo "--- origin.log ---"
tail -n 15 "$DATA/origin.log" 2>/dev/null || true

echo
echo "== 5) Decode probe =="
if [ -s "$DATA/recv.h264" ]; then
  docker run --rm -v "$DATA:/data:ro" "$TESTBED" \
    ffprobe -hide_banner -v error \
    -show_entries stream=codec_name,width,height \
    -count_frames -show_entries stream=nb_read_frames \
    -of default=nw=1 /data/recv.h264 2>&1 | head -10
fi
