#!/usr/bin/env bash
# Quick check of the ablation modes on a clean path.
set -uo pipefail
cd /root/kf-moq
for m in prio ttl; do
  MODE="$m" PROFILE=clean DUR=6 bash run_cpp_test.sh > "/tmp/chk_${m}.log" 2>&1
  echo "== mode=$m =="
  head -n 4 /root/kf-test/pub_trace.csv
  tail -n 2 /root/kf-test/sub.log
done
EXTRA_ARGS="--pb-ttl 1000" MODE=tune PROFILE=clean DUR=6 bash run_cpp_test.sh > /tmp/chk_tune.log 2>&1
echo "== mode=tune pb-ttl=1000 =="
head -n 5 /root/kf-test/pub_trace.csv
tail -n 2 /root/kf-test/sub.log
