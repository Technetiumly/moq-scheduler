#!/usr/bin/env bash
# Relay-mode repeated comparison: kf_publisher -> LAPS -> [shaper] -> kf_subscriber.
# Env: PROFILE, DUR, REPS, MODES ("fifo keyframe" etc.), EXTRA_ARGS, SUMMARY_TAG
set -uo pipefail
cd /root/kf-moq
PROFILE="${PROFILE:-loss10}"
DUR="${DUR:-15}"
REPS="${REPS:-8}"
MODES="${MODES:-fifo keyframe}"
SUMMARY_TAG="${SUMMARY_TAG:-$PROFILE}"
SEED_BASE="${SEED_BASE:-1}"
EXTRA_ARGS="${EXTRA_ARGS:-}"
export EXTRA_ARGS
OUT="/root/kf-test-relay/compare_${SUMMARY_TAG}.csv"
mkdir -p /root/kf-test-relay
echo "mode,rep,objects,bytes,p50_ms,p95_ms,kf_p50_ms,kf_p95_ms,pub_frames" > "$OUT"

for rep in $(seq 1 "$REPS"); do
  for mode in $MODES; do
    MODE="$mode" PROFILE="$PROFILE" DUR="$DUR" SEED="$((SEED_BASE + rep - 1))" \
      bash run_relay_test.sh > "/tmp/kfr_${mode}_${rep}.log" 2>&1
    RUN_DIR="/root/kf-test-relay/cmp_${SUMMARY_TAG}/${mode}_r${rep}"
    mkdir -p "$RUN_DIR"
    cp /root/kf-test-relay/recv.h264 /root/kf-test-relay/objects.csv \
       /root/kf-test-relay/pub_trace.csv /root/kf-test-relay/shaper.log \
       /root/kf-test-relay/pub.log /root/kf-test-relay/sub.log \
       /root/kf-test-relay/relay.log "$RUN_DIR/" 2>/dev/null || true
    python3 - "$mode" "$rep" "$PROFILE" "$OUT" <<'PY'
import csv, re, sys
mode, rep, profile, out = sys.argv[1:5]
log = open(f"/tmp/kfr_{mode}_{rep}.log").read()
m = re.search(r"objects=(\d+) bytes=(\d+)", log)
objs = int(m.group(1)) if m else 0
byts = int(m.group(2)) if m else 0
mp = re.search(r"done frames=(\d+)", log)
pub = int(mp.group(1)) if mp else 0

lats, kf_lats = [], []
try:
    for r in csv.DictReader(open("/root/kf-test-relay/objects.csv")):
        try:
            v = float(r["latency_ms"])
        except Exception:
            continue
        if v >= 0:
            lats.append(v)
            if r["subgroup_id"] == "0":
                kf_lats.append(v)
except Exception:
    pass

def pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    return round(s[min(len(s) - 1, int(round(q * (len(s) - 1))))], 2)

p50, p95 = pct(lats, 0.5), pct(lats, 0.95)
kf50, kf95 = pct(kf_lats, 0.5), pct(kf_lats, 0.95)
with open(out, "a") as f:
    f.write(f"{mode},{rep},{objs},{byts},{p50},{p95},{kf50},{kf95},{pub}\n")
print(profile, mode, rep, "objs", objs, "pub", pub, "p50", p50, "p95", p95, "kf_p50", kf50, "kf_p95", kf95)
PY
  done
done

echo "== summary =="
cat "$OUT"
python3 - "$OUT" <<'PY'
import csv, statistics, sys
rows = list(csv.DictReader(open(sys.argv[1])))
modes = []
for r in rows:
    if r["mode"] not in modes:
        modes.append(r["mode"])
for mode in modes:
    rs = [r for r in rows if r["mode"] == mode and r["objects"] not in ("0", "")]
    def mean(k):
        v = [float(r[k]) for r in rs if r[k] not in ("", "None")]
        return statistics.mean(v) if v else float("nan")
    print(f"{mode}: n={len(rs)} objects={mean('objects'):.1f} pub={mean('pub_frames'):.1f} "
          f"p50={mean('p50_ms'):.1f}ms p95={mean('p95_ms'):.1f}ms "
          f"kf_p50={mean('kf_p50_ms'):.1f}ms kf_p95={mean('kf_p95_ms'):.1f}ms")
PY
