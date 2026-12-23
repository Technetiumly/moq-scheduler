#!/usr/bin/env bash
set -uo pipefail
for ip in 104.26.3.138 172.67.69.152 107.173.39.67 107.175.190.198 104.26.2.138; do
  if timeout 5 bash -c "echo > /dev/tcp/${ip}/443" 2>/dev/null; then
    echo "OK   ${ip}"
  else
    echo "FAIL ${ip}"
  fi
done
