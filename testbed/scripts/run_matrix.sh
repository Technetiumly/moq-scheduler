#!/usr/bin/env bash
# Official matrix: default 7 profiles x 5 runs x 300s (per experiment-spec.md).
# Usage:
#   PROFILES="clean loss10" DUR=60 REPEAT=3 ./scripts/run_matrix.sh
#   ./scripts/run_matrix.sh                 # full run (about 7*5*(300+5)s ~ 3 hours)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

export DUR="${DUR:-300}"
export REPEAT="${REPEAT:-5}"
export PROFILES="${PROFILES:-clean loss5 loss10 loss20 loss30 bw2 bw5}"

echo "matrix: PROFILES=$PROFILES DUR=$DUR REPEAT=$REPEAT"
exec "$HERE/pilot.sh"
