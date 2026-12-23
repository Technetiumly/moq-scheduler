#!/usr/bin/env bash
# Compute PSNR / SSIM (raw values) between the reference and received videos.
#
# Note: packet loss on a weak link drops frames, so direct frame-by-frame
# comparison would misalign. This script only outputs raw ffmpeg stats; the
# "frame-aligned PSNR" used in the paper requires alignment by frame number first (see README TODO).
set -euo pipefail

ref="${1:?usage: psnr.sh <reference_video> <received_video>}"
got="${2:?usage: psnr.sh <reference_video> <received_video>}"

echo "== PSNR =="
ffmpeg -hide_banner -i "$ref" -i "$got" -lavfi "[0:v][1:v]psnr" -f null - 2>&1 \
  | grep -Ei 'PSNR|average' || true

echo
echo "== SSIM =="
ffmpeg -hide_banner -i "$ref" -i "$got" -lavfi "[0:v][1:v]ssim" -f null - 2>&1 \
  | grep -Ei 'SSIM' || true
