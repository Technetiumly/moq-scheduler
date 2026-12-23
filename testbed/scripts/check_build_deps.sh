#!/usr/bin/env bash
set -uo pipefail
cd /root/moq-src

echo "== Key dependencies in Cargo.lock =="
grep -E '^name = "(ring|aws-lc-sys|openssl-sys|cmake|bindgen|libz-sys|zstd-sys|nasm|cc|perl)"' Cargo.lock | sort -u

echo
echo "== Crates that may trigger cmake/clang =="
grep -E '^name = "(aws-lc-sys|libz-sys|zstd-sys|bindgen|ring)"' Cargo.lock | sort -u

echo
echo "== Source size (excluding .git/target) =="
du -sh --exclude=.git --exclude=target . 2>/dev/null
