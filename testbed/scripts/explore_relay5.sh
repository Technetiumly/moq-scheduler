#!/usr/bin/env bash
set -uo pipefail
F=/root/moq-src/rs/moq-net/src/lite/publisher.rs

echo "== key symbols =="
grep -n "enum Hole\|struct GroupServe\|impl GroupServe\|fn poll_serve\|struct SendGroups\|fn send_group\|outcomes.dropped\|GroupDrop::\|Hole::" "$F" | head -80

echo
echo "== Hole definition =="
grep -n "enum Hole" "$F" | head -2
