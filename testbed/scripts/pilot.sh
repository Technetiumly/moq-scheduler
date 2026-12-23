#!/usr/bin/env bash
# Pilot: run clean / loss10 / loss20 REPEAT times each, collecting delivery rate, byte count, tc stats.
# Does not modify any MoQ code; used to validate the measurement pipeline.
set -uo pipefail

MEDIA=/root/moq-testbed/media
OUT=${OUT:-/root/moq-testbed/data/pilot}
IMG=docker.1panel.live/moqdev/moq:latest
TESTBED=moq-testbed:latest
NET=moq-testbed_moqnet
IP=172.28.0.40
FPS=30
DUR=${DUR:-20}
REPEAT=${REPEAT:-2}
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NS="$HERE/netem_apply_ns.sh"

mkdir -p "$OUT"

IFS=' ' read -r -a profiles <<< "${PROFILES:-clean loss10 loss20}"

start_origin() {
  local tag=$1 dir=$2
  docker rm -f "ff-$tag" "moq-origin-$tag" >/dev/null 2>&1 || true
  (
    docker run --rm --name "ff-$tag" -i -v "$MEDIA:/media:ro" "$TESTBED" \
      ffmpeg -hide_banner -loglevel error -stream_loop -1 -re -i /media/test.mp4 \
        -c:v copy -bsf:v h264_mp4toannexb -f h264 - \
    | docker run --rm --name "moq-origin-$tag" --network "$NET" --ip "$IP" -i \
        "$IMG" --listen 0.0.0.0:4443 --listen-tls-generate localhost \
        --auth-public "" import --broadcast cam1.hang h264
  ) > "$dir/origin.log" 2>&1 &
}

apply_netem() {
  local tag=$1 profile=$2
  case "$profile" in
    clean)  return 0 ;;
    loss5)  "$NS" apply "moq-origin-$tag" eth0 10mbit  50ms 10ms 0  5 25 70 0.1 ;;
    loss10) "$NS" apply "moq-origin-$tag" eth0 10mbit  80ms 20ms 0 10 30 70 0.1 ;;
    loss20) "$NS" apply "moq-origin-$tag" eth0  5mbit 120ms 30ms 0 20 40 60 0.1 ;;
    loss30) "$NS" apply "moq-origin-$tag" eth0  2mbit 200ms 50ms 0 30 50 50 0.1 ;;
    bw2)    "$NS" apply "moq-origin-$tag" eth0  2mbit 100ms 20ms 0 10 30 70 0.1 ;;
    bw5)    "$NS" apply "moq-origin-$tag" eth0  5mbit  80ms 15ms 0 10 30 70 0.1 ;;
    *) echo "unknown profile $profile" >&2; return 1 ;;
  esac
}

run_trial() {
  local profile=$1 rep=$2
  local tag="${profile}_r${rep}"
  local dir="$OUT/$tag"
  mkdir -p "$dir"

  echo "==> $tag"
  start_origin "$tag" "$dir"
  sleep 4

  apply_netem "$tag" "$profile" > "$dir/netem.log" 2>&1 || true
  sleep 1

  local sub_start
  sub_start=$(date +%s%N)
  timeout "$DUR" docker run --rm --name "sub-$tag" --network "$NET" "$IMG" \
    --connect "moqt://${IP}:4443" --connect-tls-insecure \
    export --broadcast cam1.hang h264 2> "$dir/sub.log" \
    | python3 "$HERE/../analysis/frame_log.py" \
        --out "$dir/recv.h264" --log "$dir/frames.csv" \
        --summary "$dir/frames.json" --start-ns "$sub_start" >/dev/null
  local rc=${PIPESTATUS[0]}

  local pid
  pid=$(docker inspect -f '{{.State.Pid}}' "moq-origin-$tag" 2>/dev/null || true)
  if [[ -n "$pid" && "$pid" != "0" ]]; then
    nsenter -t "$pid" -n tc -s qdisc show dev eth0 > "$dir/tc.txt" 2>&1 || true
  fi

  "$NS" clear "moq-origin-$tag" eth0 >/dev/null 2>&1 || true
  docker rm -f "sub-$tag" "moq-origin-$tag" "ff-$tag" >/dev/null 2>&1 || true

  local size frames keyframes first_ms ratio kf_pct
  size=$(stat -c%s "$dir/recv.h264" 2>/dev/null || echo 0)
  if [ -f "$dir/frames.json" ]; then
    read -r frames keyframes first_ms <<< "$(python3 -c "
import json
d=json.load(open('$dir/frames.json'))
ff=d.get('first_frame_ms')
print(d['frames'], d['keyframes'], ff if ff is not None else -1)
")"
  else
    frames=0; keyframes=0; first_ms=-1
  fi
  local expected=$((FPS * DUR))
  ratio=$(awk -v f="$frames" -v e="$expected" 'BEGIN{printf "%.1f", (e>0?100*f/e:0)}')
  kf_pct=$(awk -v k="$keyframes" -v f="$frames" 'BEGIN{printf "%.1f", (f>0?100*k/f:0)}')

  printf "%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n" \
    "$tag" "$profile" "$rep" "$frames" "$expected" "$size" "$ratio" \
    "$keyframes" "$kf_pct" "$first_ms" >> "$OUT/summary.csv"
  echo "    frames=$frames/$expected ($ratio%) kf=$keyframes first=${first_ms}ms bytes=$size rc=$rc"
}

echo "tag,profile,rep,frames,expected,bytes,delivery_pct,keyframes,kf_pct,first_frame_ms" > "$OUT/summary.csv"

for p in "${profiles[@]}"; do
  for r in $(seq 1 "$REPEAT"); do
    run_trial "$p" "$r"
  done
done

echo
echo "== summary =="
column -t -s, "$OUT/summary.csv" 2>/dev/null || cat "$OUT/summary.csv"
