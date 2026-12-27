#!/usr/bin/env bash
# Single E1 trial natively on the server (no Docker / no root).
# moq-shaper emulates the weak link (instead of netem); moq --listen is the origin, moq export is the subscriber.
# Env vars: PROFILE STRATEGY REP DUR SLOT OUT
set -uo pipefail

BASE="${BASE:-$HOME/moq-testbed}"
BIN="${BIN:-$HOME/moq-src/target/release}"
MEDIA="$BASE/media"

DUR="${DUR:-30}"
PROFILE="${PROFILE:-clean}"
STRATEGY="${STRATEGY:-fifo}"
REP="${REP:-1}"
SLOT="${SLOT:-0}"
OUT="${OUT:-$BASE/data/e1_native/${STRATEGY}_${PROFILE}_r${REP}}"
TRACK_BPS="${TRACK_BPS:-2000000}"
GOP="${GOP:-30}"
BCAST=cam1.hang

ORIGIN_PORT=$((22000 + SLOT))
SHAPER_PORT=$((23000 + SLOT))

mkdir -p "$OUT"
rm -f "$OUT/trace.jsonl" "$OUT/recv.h264"

case "$PROFILE" in
  clean)  SHAPER="" ;;
  loss5)  SHAPER="--rate 10000000 --delay 25ms --jitter 5ms --loss 0.05 --reorder 0.01" ;;
  loss10) SHAPER="--rate 10000000 --delay 40ms --jitter 10ms --loss 0.10 --reorder 0.02" ;;
  loss20) SHAPER="--rate 5000000 --delay 60ms --jitter 15ms --loss 0.20 --reorder 0.03" ;;
  loss30) SHAPER="--rate 2000000 --delay 100ms --jitter 25ms --loss 0.30 --reorder 0.05" ;;
  bw1)    SHAPER="--rate 1000000 --delay 50ms --jitter 10ms --loss 0.01 --reorder 0.01" ;;
  bw2)    SHAPER="--rate 2000000 --delay 50ms --jitter 10ms --loss 0.01 --reorder 0.01" ;;
  bw5)    SHAPER="--rate 5000000 --delay 40ms --jitter 8ms --loss 0.01 --reorder 0.01" ;;
  *) echo "unknown profile: $PROFILE" >&2; exit 2 ;;
esac

SCHED_ENV=()
if [ "$STRATEGY" = "budget" ]; then
  SCHED_ENV=(MOQNET_SCHED=budget MOQNET_TRACK_BPS="$TRACK_BPS" MOQNET_GOP="$GOP")
elif [ "$STRATEGY" = "deadline" ]; then
  SCHED_ENV=(MOQNET_SCHED=deadline MOQNET_DEADLINE_MS="${DEADLINE_MS:-1200}")
fi

pkill -f "moq --listen 127.0.0.1:${ORIGIN_PORT}" 2>/dev/null || true
pkill -f "moq-shaper --listen 127.0.0.1:${SHAPER_PORT}" 2>/dev/null || true
sleep 0.3

(
  python3 "$BASE/pace_h264.py" --input "$MEDIA/test.h264" --fps 30 2>>"$OUT/origin.log" \
  | timeout $((DUR + 10)) env MOQNET_TRACE_FILE="$OUT/trace.jsonl" "${SCHED_ENV[@]}" \
      "$BIN/moq" --listen "127.0.0.1:${ORIGIN_PORT}" --listen-tls-generate localhost \
      --auth-public "" import --broadcast "$BCAST" h264
) > "$OUT/origin.log" 2>&1 &

if [ -n "$SHAPER" ]; then
  # shellcheck disable=SC2086
  "$BIN/moq-shaper" --listen "127.0.0.1:${SHAPER_PORT}" \
    --target "127.0.0.1:${ORIGIN_PORT}" $SHAPER --seed "${SEED:-1}" \
    > "$OUT/shaper.log" 2>&1 &
  CONNECT_PORT=$SHAPER_PORT
else
  CONNECT_PORT=$ORIGIN_PORT
fi

sleep 4

SUB_START=$(date +%s%N)
timeout "$DUR" "$BIN/moq" --connect "moqt://127.0.0.1:${CONNECT_PORT}" --connect-tls-insecure \
  export --broadcast "$BCAST" h264 2> "$OUT/sub.log" \
  | python3 "$BASE/frame_log.py" --out "$OUT/recv.h264" --log "$OUT/frames.csv" \
      --summary "$OUT/frames.json" --start-ns "$SUB_START" >/dev/null

pkill -f "moq --listen 127.0.0.1:${ORIGIN_PORT}" 2>/dev/null || true
pkill -f "moq-shaper --listen 127.0.0.1:${SHAPER_PORT}" 2>/dev/null || true

if [ -s "$OUT/recv.h264" ] && [ -f "$OUT/frames.csv" ]; then
  python3 "$BASE/latency_parse.py" --recv "$OUT/recv.h264" --frames "$OUT/frames.csv" \
    --out "$OUT/latency.json" >/dev/null 2>&1 || true
fi

python3 - "$OUT" "$PROFILE" "$STRATEGY" "$REP" "$DUR" <<'PY'
import json, os, sys
out, profile, strategy, rep, dur = sys.argv[1:6]
try:
    fr = json.load(open(os.path.join(out, "frames.json")))
except Exception:
    fr = {"frames": 0, "keyframes": 0, "first_frame_ms": None}
try:
    lat = json.load(open(os.path.join(out, "latency.json")))
except Exception:
    lat = {}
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
    "lat_p50_ms": lat.get("latency_p50_ms"), "lat_p95_ms": lat.get("latency_p95_ms"),
    "lat_mean_ms": lat.get("latency_mean_ms"), "stalls": lat.get("stalls_gt_200ms"),
}
print(json.dumps(row))
PY
