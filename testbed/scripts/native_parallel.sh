#!/usr/bin/env bash
# Native (server) parallel E1 matrix: JOBS workers, each owning a slot (separate ports).
# Usage (on the server): JOBS=8 PROFILES="clean loss10 loss20" REPEAT=3 DUR=60 bash native_parallel.sh
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE="${BASE:-$HOME/moq-testbed}"
DUR="${DUR:-30}"
REPEAT="${REPEAT:-3}"
PROFILES="${PROFILES:-clean loss10 loss20}"
STRATEGIES="${STRATEGIES:-fifo budget}"
JOBS="${JOBS:-8}"
OUTROOT="${OUTROOT:-$BASE/data/e1_native}"
SUMMARY="$OUTROOT/summary.csv"

mkdir -p "$OUTROOT"
echo "profile,strategy,rep,dur,recv_frames,recv_keyframes,first_frame_ms,fwd_groups,fwd_frames,drops,rate_min,rate_max,lat_p50_ms,lat_p95_ms,lat_mean_ms,stalls" > "$SUMMARY"

jobs=()
for strat in $STRATEGIES; do
  for prof in $PROFILES; do
    for rep in $(seq 1 "$REPEAT"); do
      jobs+=("$strat $prof $rep")
    done
  done
done

run_one() {
  local slot=$1 strat=$2 prof=$3 rep=$4
  local out="$OUTROOT/${strat}_${prof}_r${rep}"
  local line row
  echo "start slot=$slot $strat/$prof/r$rep"
  line=$(PROFILE="$prof" STRATEGY="$strat" REP="$rep" DUR="$DUR" OUT="$out" SLOT="$slot" \
    bash "$HERE/native_run.sh" | tail -n 1)
  row=$(echo "$line" | python3 -c "import sys,json; d=json.load(sys.stdin); keys=['profile','strategy','rep','dur','recv_frames','recv_keyframes','first_frame_ms','fwd_groups','fwd_frames','drops','rate_min','rate_max','lat_p50_ms','lat_p95_ms','lat_mean_ms','stalls']; print(','.join('' if d.get(k) is None else str(d.get(k)) for k in keys))")
  ( flock 9; echo "$row" >> "$SUMMARY" ) 9>"$SUMMARY.lock"
  echo "done slot=$slot $strat/$prof/r$rep: $line"
}

echo "jobs=${#jobs[@]} JOBS=$JOBS DUR=$DUR"

for w in $(seq 0 $((JOBS - 1))); do
  (
    i=$w
    while [ "$i" -lt "${#jobs[@]}" ]; do
      read -r strat prof rep <<< "${jobs[$i]}"
      run_one "$w" "$strat" "$prof" "$rep"
      i=$((i + JOBS))
    done
  ) &
done
wait

echo
echo "== summary =="
cat "$SUMMARY"
