#!/usr/bin/env bash
# E1 medium resume: skip (profile,strategy,rep) already present in summary.csv.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DUR="${DUR:-60}"
export REPEAT="${REPEAT:-3}"
export PROFILES="${PROFILES:-clean loss10 loss20}"
export OUTROOT="${OUTROOT:-/root/moq-testbed/data/e1_medium}"
SUMMARY="$OUTROOT/summary.csv"

mkdir -p "$OUTROOT"
if [ ! -f "$SUMMARY" ]; then
  echo "profile,strategy,rep,dur,recv_frames,recv_keyframes,first_frame_ms,fwd_groups,fwd_frames,drops,rate_min,rate_max" > "$SUMMARY"
fi

is_done() {
  local prof=$1 strat=$2 rep=$3
  awk -F, -v p="$prof" -v s="$strat" -v r="$rep" \
    'NR>1 && $1==p && $2==s && $3==r {found=1} END{exit !found}' "$SUMMARY"
}

for strat in fifo budget; do
  for prof in $PROFILES; do
    for rep in $(seq 1 "$REPEAT"); do
      if is_done "$prof" "$strat" "$rep"; then
        echo "skip $strat/$prof/r$rep (done)"
        continue
      fi
      out="$OUTROOT/${strat}_${prof}_r${rep}"
      echo "==> $strat / $prof / r$rep"
      line=$(PROFILE="$prof" STRATEGY="$strat" REP="$rep" DUR="$DUR" OUT="$out" \
        bash "$HERE/e1_run.sh" | tail -n 1)
      echo "$line" | python3 -c "import sys,json; d=json.load(sys.stdin); keys=['profile','strategy','rep','dur','recv_frames','recv_keyframes','first_frame_ms','fwd_groups','fwd_frames','drops','rate_min','rate_max']; print(','.join('' if d.get(k) is None else str(d.get(k)) for k in keys))" >> "$SUMMARY"
      echo "    $line"
    done
  done
done

echo
echo "== summary =="
cat "$SUMMARY"
