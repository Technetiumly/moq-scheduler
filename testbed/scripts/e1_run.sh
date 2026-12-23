#!/usr/bin/env bash
# Single E1 trial: profile x strategy(fifo|budget) x repeat.
# Outputs one line of JSON metrics to stdout; artifacts go to the OUT directory.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MEDIA=/root/moq-testbed/media
DATA=/root/moq-testbed/data
BIN=/root/moq-testbed/bin
IMG=moq-testbed:latest
NET=moq-testbed_moqnet
SLOT="${SLOT:-0}"
TAG="${TAG:-}"
SUFFIX="${TAG:+-$TAG}"
IP="${IP:-172.28.0.$((40 + SLOT))}"
ORIGIN="moq-origin-e1$SUFFIX"
FF="ff-e1$SUFFIX"
BCAST=cam1.hang

DUR="${DUR:-20}"
PROFILE="${PROFILE:-clean}"
STRATEGY="${STRATEGY:-fifo}"
REP="${REP:-1}"
OUT="${OUT:-$DATA/e1/${STRATEGY}_${PROFILE}_r${REP}}"
TRACK_BPS="${TRACK_BPS:-2000000}"
GOP="${GOP:-30}"

mkdir -p "$OUT"
rm -f "$OUT/trace.jsonl" "$OUT/recv.h264"

case "$PROFILE" in
  clean)  NETEM_ARGS="" ;;
  loss5)  NETEM_ARGS="10mbit 50ms 10ms 0 5 25 70 0.1" ;;
  loss10) NETEM_ARGS="10mbit 80ms 20ms 0 10 30 70 0.1" ;;
  loss20) NETEM_ARGS="5mbit 120ms 30ms 0 20 40 60 0.1" ;;
  loss30) NETEM_ARGS="2mbit 200ms 50ms 0 30 50 50 0.1" ;;
  bw2)    NETEM_ARGS="2mbit 100ms 20ms 0 10 30 70 0.1" ;;
  bw5)    NETEM_ARGS="5mbit 80ms 15ms 0 10 30 70 0.1" ;;
  *) echo "unknown profile: $PROFILE" >&2; exit 2 ;;
esac

SCHED_ARGS=()
if [ "$STRATEGY" = "budget" ]; then
  SCHED_ARGS=(-e MOQNET_SCHED=budget -e "MOQNET_TRACK_BPS=$TRACK_BPS" -e "MOQNET_GOP=$GOP")
fi

docker rm -f "$FF" "$ORIGIN" >/dev/null 2>&1 || true
(
  timeout $((DUR + 15)) docker run --rm --name "$FF" -i -v "$MEDIA:/media:ro" "$IMG" \
    ffmpeg -hide_banner -loglevel error -stream_loop -1 -re -i /media/test.mp4 \
      -c:v copy -bsf:v h264_mp4toannexb -f h264 - \
  | docker run --rm --name "$ORIGIN" --network "$NET" --ip "$IP" -i \
      -v "$BIN:/opt/moq/bin:ro" -v "$OUT:/data" \
      -e MOQNET_TRACE_FILE=/data/trace.jsonl "${SCHED_ARGS[@]}" \
      "$IMG" /opt/moq/bin/moq --listen 0.0.0.0:4443 --listen-tls-generate localhost \
      --auth-public "" import --broadcast "$BCAST" h264
) > "$OUT/origin.log" 2>&1 &
sleep 4

if [ -n "$NETEM_ARGS" ]; then
  # shellcheck disable=SC2086
  "$HERE/netem_apply_ns.sh" apply "$ORIGIN" eth0 $NETEM_ARGS > "$OUT/netem.log" 2>&1 || true
  sleep 1
fi

SUB_START=$(date +%s%N)
timeout "$DUR" docker run --rm --network "$NET" -v "$BIN:/opt/moq/bin:ro" "$IMG" \
  /opt/moq/bin/moq --connect "moqt://${IP}:4443" --connect-tls-insecure \
  export --broadcast "$BCAST" h264 2> "$OUT/sub.log" \
  | python3 "$HERE/../analysis/frame_log.py" --out "$OUT/recv.h264" --log "$OUT/frames.csv" \
      --summary "$OUT/frames.json" --start-ns "$SUB_START" >/dev/null

PID=$(docker inspect -f '{{.State.Pid}}' "$ORIGIN" 2>/dev/null || true)
if [ -n "$PID" ] && [ "$PID" != "0" ]; then
  nsenter -t "$PID" -n tc -s qdisc show dev eth0 > "$OUT/tc.txt" 2>&1 || true
fi
docker rm -f "$FF" "$ORIGIN" >/dev/null 2>&1 || true

python3 - "$OUT" "$PROFILE" "$STRATEGY" "$REP" "$DUR" <<'PY'
import json, os, sys
out, profile, strategy, rep, dur = sys.argv[1:6]
try:
    fr = json.load(open(os.path.join(out, "frames.json")))
except Exception:
    fr = {"frames": 0, "keyframes": 0, "first_frame_ms": None}
trace = os.path.join(out, "trace.jsonl")
fwd = drop = fwd_frames = 0
rates = []
if os.path.exists(trace):
    for line in open(trace):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("track") != "0.avc3":
            continue
        if r.get("action") == "forward":
            fwd += 1
            fwd_frames += r.get("frames", 0)
            if r.get("rate_bps"):
                rates.append(r["rate_bps"])
        elif r.get("action") == "drop":
            drop += 1
row = {
    "profile": profile, "strategy": strategy, "rep": rep, "dur": dur,
    "recv_frames": fr.get("frames", 0), "recv_keyframes": fr.get("keyframes", 0),
    "first_frame_ms": fr.get("first_frame_ms"),
    "fwd_groups": fwd, "fwd_frames": fwd_frames, "drops": drop,
    "rate_min": min(rates) if rates else 0, "rate_max": max(rates) if rates else 0,
}
print(json.dumps(row))
PY
