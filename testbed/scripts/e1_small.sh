#!/usr/bin/env bash
# E1 small matrix: clean/loss10/loss20 x fifo/budget x 2 runs x 20s (about 6 minutes).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DUR="${DUR:-20}"
export REPEAT="${REPEAT:-2}"
export PROFILES="${PROFILES:-clean loss10 loss20}"
exec bash "$HERE/e1_matrix.sh"
