#!/usr/bin/env bash
# Quick comparison: SCHED=0 vs SCHED=1 under netem loss10, comparing received frames/keyframes and trace.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

for s in 0 1; do
  echo "================ SCHED=$s ================"
  SCHED=$s NETEM=1 DUR=15 TRACK_BPS=2000000 GOP=30 \
    bash "$HERE/wsl_trace_test.sh" >"/tmp/e1_$s.log" 2>&1
  cp /root/moq-testbed/data/trace.jsonl "/tmp/trace_$s.jsonl"
  cp /root/moq-testbed/data/recv_trace.h264 "/tmp/recv_$s.h264"

  python3 "$HERE/../analysis/frame_log.py" \
    --out "/tmp/out_$s" --log "/tmp/frames_$s.csv" --summary "/tmp/frames_$s.json" \
    < "/tmp/recv_$s.h264" >/dev/null
  echo "recv: $(cat /tmp/frames_$s.json)"
  echo "trace events: $(wc -l < /tmp/trace_$s.jsonl)"
  python3 - "$s" <<'PY'
import json, sys
s = sys.argv[1]
rows = [json.loads(l) for l in open(f"/tmp/trace_{s}.jsonl")]
fwd = [r for r in rows if r["action"] == "forward" and r["track"] == "0.avc3"]
drops = [r for r in rows if r["action"] == "drop"]
subs = sorted({r["sub"] for r in fwd})
print(f"video forward events: {len(fwd)} subs={subs}")
by_sub = {}
for r in fwd:
    by_sub.setdefault(r["sub"], []).append(r)
for sub, rs in by_sub.items():
    frames = sum(r["frames"] for r in rs)
    rates = [r["rate_bps"] for r in rs]
    print(f"  sub {sub}: events={len(rs)} frames_sum={frames} rate_bps_min={min(rates)} rate_bps_max={max(rates)}")
print(f"drops: {len(drops)}")
PY
done
