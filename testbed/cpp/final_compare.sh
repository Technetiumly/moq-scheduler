#!/usr/bin/env bash
# Final higher-n comparison (n=8, DUR=15).
set -uo pipefail
cd /root/kf-moq

PROFILE=loss10 MODES="fifo ttl keyframe" REPS=8 DUR=15 SUMMARY_TAG=final_loss10 \
  bash compare_loss10.sh > /root/kf-test/final_loss10.log 2>&1

PROFILE=loss10 MODES="fifo tune" EXTRA_ARGS="--pb-ttl 2000" REPS=8 DUR=15 SUMMARY_TAG=final_loss10_ttl2000 \
  bash compare_loss10.sh > /root/kf-test/final_loss10_ttl2000.log 2>&1

PROFILE=loss20 MODES="fifo tune" EXTRA_ARGS="--pb-ttl 2000" REPS=8 DUR=15 SUMMARY_TAG=final_loss20_ttl2000 \
  bash compare_loss10.sh > /root/kf-test/final_loss20_ttl2000.log 2>&1

echo ALL_DONE
