#!/usr/bin/env bash
set -uo pipefail
cd /root/moq-src

echo "== bindgen in Cargo.toml =="
grep -R "bindgen" -n --include=Cargo.toml . | head -20

echo
echo "== cmake in Cargo.toml =="
grep -R "cmake" -n --include=Cargo.toml . | head -20

echo
echo "== bindgen version in Cargo.lock =="
grep -A2 '^name = "bindgen"' Cargo.lock | head -5
