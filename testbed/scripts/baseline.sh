#!/usr/bin/env bash
# Baseline batch: default clean / loss10 / loss20, 60s x 3 runs.
# Data goes to data/baseline without overwriting pilot.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DUR="${DUR:-60}"
export REPEAT="${REPEAT:-3}"
export PROFILES="${PROFILES:-clean loss10 loss20}"
export OUT="${OUT:-/root/moq-testbed/data/baseline}"
exec bash "$HERE/pilot.sh"
