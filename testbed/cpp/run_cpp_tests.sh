#!/usr/bin/env bash
# One-click C/C++ test runner for a configured libquicr build directory.
# Usage: KF_BUILD_DIR=/path/to/kf-moq/build ./run_cpp_tests.sh
set -euo pipefail

if ! command -v cmake >/dev/null 2>&1 && [ -f "$HOME/miniconda3/etc/profile.d/conda.sh" ]; then
  # shellcheck disable=SC1091
  source "$HOME/miniconda3/etc/profile.d/conda.sh"
  conda activate moqcpp
fi

BUILD_DIR="${KF_BUILD_DIR:-$HOME/moq_bundle/kf-moq/build}"
if [ ! -f "$BUILD_DIR/CMakeCache.txt" ]; then
  echo "CMake build directory not configured: $BUILD_DIR" >&2
  echo "Configure kf-moq against libquicr first (see testbed/README.md)." >&2
  exit 2
fi

cmake --build "$BUILD_DIR" -j 4
ctest --test-dir "$BUILD_DIR" --output-on-failure
