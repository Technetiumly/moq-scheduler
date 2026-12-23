#!/usr/bin/env bash
set -uo pipefail

MEDIA=/root/moq-testbed/media
DATA=/root/moq-testbed/data
IMG=docker.1panel.live/moqdev/moq:latest
TESTBED=moq-testbed:latest
NET=moq-testbed_moqnet
IP=172.28.0.40

mkdir -p "$DATA"

echo "== origin: --auth-public '' / broadcast cam1.hang =="
docker rm -f moq-origin >/dev/null 2>&1 || true
(
  timeout 55 docker run --rm -i -v "$MEDIA:/media:ro" "$TESTBED" \
    ffmpeg -hide_banner -loglevel error -stream_loop -1 -re -i /media/test.mp4 \
      -c:v copy -bsf:v h264_mp4toannexb -f h264 - \
  | docker run --rm --name moq-origin --network "$NET" --ip "$IP" -i \
      "$IMG" --listen 0.0.0.0:4443 --listen-tls-generate localhost \
      --auth-public "" import --broadcast cam1.hang h264
) > "$DATA/origin2.log" 2>&1 &
sleep 5

run_exp() {
  local name=$1 url=$2 bcast=$3 out=$4
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker run --rm --name "$name" --network "$NET" "$IMG" \
    --connect "$url" --connect-tls-insecure \
    export --broadcast "$bcast" h264 > "$out" 2>"$out.log" &
  echo $!
}

echo "== Parallel subscriptions =="
P1=$(run_exp a1 "moqt://${IP}:4443" "cam1.hang"      "$DATA/a1.h264")
P2=$(run_exp a2 "moqt://${IP}:4443" "anon/cam1.hang" "$DATA/a2.h264")
P3=$(run_exp a3 "moqt://${IP}:4443/anon" "cam1.hang" "$DATA/a3.h264")

sleep 12
docker stop a1 a2 a3 >/dev/null 2>&1 || true
wait "$P1" "$P2" "$P3" 2>/dev/null || true
docker rm -f moq-origin >/dev/null 2>&1 || true

echo
for n in a1 a2 a3; do
  echo "== $n: $(stat -c%s "$DATA/$n.h264" 2>/dev/null || echo 0) bytes =="
  grep -iE 'unauth|subscrib|error|connected' "$DATA/$n.h264.log" | tail -n 5 || true
  echo
done

echo "== Key origin log lines =="
grep -iE 'unauth|subscrib|error|catalog|publish' "$DATA/origin2.log" | tail -n 10 || true
