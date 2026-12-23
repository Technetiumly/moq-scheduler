#!/usr/bin/env bash
# Run frame-aligned PSNR/SSIM on every run dir under a directory.
set -uo pipefail
DIR="${1:-/root/moq-testbed/data/e1_medium}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

for d in "$DIR"/*/; do
  [ -d "$d" ] || continue
  recv="$d/recv.h264"
  out="$d/psnr.json"
  if [ -s "$recv" ]; then
    echo "== $(basename "$d")"
    python3 "$HERE/psnr_align.py" --recv "$recv" --out "$out" || echo "FAILED $d"
  else
    echo '{"n_recv":0}' > "$out"
    echo "== $(basename "$d") empty"
  fi
done
