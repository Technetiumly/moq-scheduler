#!/usr/bin/env bash
# E1 medium matrix: clean/loss10/loss20 x fifo/budget x 3 runs x 60s (about 22 minutes).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DUR="${DUR:-60}"
export REPEAT="${REPEAT:-3}"
export PROFILES="${PROFILES:-clean loss10 loss20}"
export OUTROOT="${OUTROOT:-/root/moq-testbed/data/e1_medium}"
exec bash "$HERE/e1_matrix.sh"
