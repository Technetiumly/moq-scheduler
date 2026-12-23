#!/usr/bin/env bash
set -uo pipefail

MEDIA=/root/moq-testbed/media
DATA=/root/moq-testbed/data
IMG=docker.1panel.live/moqdev/moq:latest
TESTBED=moq-testbed:latest
NET=moq-testbed_moqnet
IP=172.28.0.40
URL="moqt://${IP}:4443/anon"

mkdir -p "$DATA"

echo "== Start origin (loop 60s) =="
docker rm -f moq-origin >/dev/null 2>&1 || true
(
  timeout 60 docker run --rm -i -v "$MEDIA:/media:ro" "$TESTBED" \
    ffmpeg -hide_banner -loglevel error -stream_loop -1 -re -i /media/test.mp4 \
      -c:v copy -bsf:v h264_mp4toannexb -f h264 - \
  | docker run --rm --name moq-origin --network "$NET" --ip "$IP" -i \
      "$IMG" --listen 0.0.0.0:4443 --listen-tls-generate localhost \
      --auth-public anon import --broadcast cam1.hang h264
) > "$DATA/origin.log" 2>&1 &
sleep 5

run_exp() {
  local name=$1 bcast=$2 out=$3
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker run --rm --name "$name" --network "$NET" "$IMG" \
    --connect "$URL" --connect-tls-insecure \
    export --broadcast "$bcast" h264 > "$out" 2>"$out.log" &
  echo $!
}

echo "== Parallel subscriptions over three paths =="
P1=$(run_exp expA "cam1.hang"      "$DATA/recvA.h264")
P2=$(run_exp expB "anon/cam1.hang" "$DATA/recvB.h264")
P3=$(run_exp expC "/cam1.hang"     "$DATA/recvC.h264")

sleep 12

docker stop expA expB expC >/dev/null 2>&1 || true
wait "$P1" "$P2" "$P3" 2>/dev/null || true
docker rm -f moq-origin >/dev/null 2>&1 || true

echo
for f in A B C; do
  out="$DATA/recv${f}.h264"
  echo "== $f: $(stat -c%s "$out" 2>/dev/null || echo 0) bytes =="
  tail -n 6 "$out.log" 2>/dev/null || true
  echo
done
