#!/usr/bin/env bash
# Quick check: default clean + loss10, 1 run of 15s each.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DUR="${DUR:-15}"
export REPEAT="${REPEAT:-1}"
export PROFILES="${PROFILES:-clean loss10}"
exec bash "$HERE/pilot.sh"
