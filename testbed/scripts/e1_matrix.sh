#!/usr/bin/env bash
# E1 matrix: strategy(fifo|budget) x profile x repeat.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUTROOT="${OUTROOT:-/root/moq-testbed/data/e1}"
mkdir -p "$OUTROOT"

SUMMARY="$OUTROOT/summary.csv"
echo "profile,strategy,rep,dur,recv_frames,recv_keyframes,first_frame_ms,fwd_groups,fwd_frames,drops,rate_min,rate_max" > "$SUMMARY"

for strat in fifo budget; do
  for prof in ${PROFILES:-clean loss10 loss20}; do
    for rep in $(seq 1 "${REPEAT:-2}"); do
      out="$OUTROOT/${strat}_${prof}_r${rep}"
      echo "==> $strat / $prof / r$rep"
      line=$(PROFILE="$prof" STRATEGY="$strat" REP="$rep" DUR="${DUR:-20}" OUT="$out" \
        bash "$HERE/e1_run.sh" | tail -n 1)
      echo "$line" | python3 -c "import sys,json; d=json.load(sys.stdin); keys=['profile','strategy','rep','dur','recv_frames','recv_keyframes','first_frame_ms','fwd_groups','fwd_frames','drops','rate_min','rate_max']; print(','.join('' if d.get(k) is None else str(d.get(k)) for k in keys))" >> "$SUMMARY"
      echo "    $line"
    done
  done
done

echo
echo "== summary =="
cat "$SUMMARY"
