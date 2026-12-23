#!/usr/bin/env bash
# Parameter matrix scan: for each profile x REPEAT times, run trial.sh and archive.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"

CSV="${CSV:-$ROOT/profiles/matrix.csv}"
OUT="${OUT:-$ROOT/data/runs}"
DUR="${DUR:-300}"
REPEAT="${REPEAT:-5}"
CONT="${CONT:-moq-pub}"
IFACE="${IFACE:-eth0}"

[[ -f "$CSV" ]] || { echo "matrix not found: $CSV" >&2; exit 1; }
mkdir -p "$OUT"

echo "matrix=$CSV"
echo "out=$OUT  dur=${DUR}s  repeat=$REPEAT  iface=$CONT:$IFACE"

tail -n +2 "$CSV" | while IFS=, read -r name rate delay jitter loss gp gr h k; do
  # Skip blank lines / comments
  [[ -z "${name:-}" || "$name" == \#* ]] && continue

  for r in $(seq 1 "$REPEAT"); do
    run="$OUT/${name}__r${r}"
    mkdir -p "$run"
    echo "==> profile=$name trial=$r"

    "$HERE/netem_apply.sh" apply "$CONT" "$IFACE" \
      "$rate" "$delay" "$jitter" "$loss" "$gp" "$gr" "$h" "$k" \
      >"$run/netem.log" 2>&1
    sleep 2

    "$HERE/trial.sh" "$run" "$DUR" || echo "!! trial failed: $run"

    "$HERE/netem_apply.sh" clear "$CONT" "$IFACE" >/dev/null 2>&1 || true
  done
done

echo "done -> $OUT"
