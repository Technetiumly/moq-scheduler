#!/usr/bin/env bash
# Full-profile exploratory matrix: 7 profiles x 3 runs x 120s (about 45 minutes).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DUR="${DUR:-120}"
export REPEAT="${REPEAT:-3}"
export OUT="${OUT:-/root/moq-testbed/data/matrix_120x3}"
export PROFILES="${PROFILES:-clean loss5 loss10 loss20 loss30 bw2 bw5}"
exec bash "$HERE/run_matrix.sh"
