#!/usr/bin/env bash
# Parameter matrix scan based on moq-shaper (cross-platform, recommended).
# Requires bin/moq-shaper placed in bin/ and PUB_CMD pointing to the shaper.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"

CSV="${CSV:-$ROOT/profiles/shaper_matrix.csv}"
OUT="${OUT:-$ROOT/data/runs}"
DUR="${DUR:-300}"
REPEAT="${REPEAT:-5}"

[[ -f "$CSV" ]] || { echo "matrix not found: $CSV" >&2; exit 1; }
mkdir -p "$OUT"

echo "matrix=$CSV"
echo "out=$OUT  dur=${DUR}s  repeat=$REPEAT"

tail -n +2 "$CSV" | while IFS=, read -r name rate delay jitter loss reorder seed; do
  [[ -z "${name:-}" || "$name" == \#* ]] && continue

  for r in $(seq 1 "$REPEAT"); do
    run="$OUT/${name}__r${r}"
    mkdir -p "$run"
    echo "==> profile=$name trial=$r"

    "$HERE/shaper_apply.sh" apply "$rate" "$delay" "$jitter" "$loss" "$reorder" "$seed" \
      >"$run/shaper.log" 2>&1
    sleep 1

    "$HERE/trial.sh" "$run" "$DUR" || echo "!! trial failed: $run"

    "$HERE/shaper_apply.sh" clear >/dev/null 2>&1 || true
  done
done

echo "done -> $OUT"
