#!/bin/bash
# DX QA Local Development Script
#
# Purpose: Fast iteration for Softmax developers. Build -> clean install -> test -> teardown.
# No network, no registry pollution.
#
# Prerequisites:
#   pip install build twine pytest
#
# Usage:
#   ./devops/dx-qa/run-dx-qa-local.sh
#
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
REPO_ROOT="$(cd "$PROJECT_ROOT/../.." && pwd)"
CLEAN_ENV="$PROJECT_ROOT/.dx-qa-env"
DIST_DIR="$PROJECT_ROOT/dist"

echo "=== cogames Local DX QA ==="
echo "Project root: $PROJECT_ROOT"
echo ""

# Cleanup function for both success and failure
cleanup() {
  echo ""
  echo "Cleaning up..."
  # Deactivate venv if active (check if function exists)
  if type deactivate &> /dev/null 2>&1; then
    deactivate 2> /dev/null || true
  fi
  rm -rf "$CLEAN_ENV"
  echo "Cleanup complete."
}

# Set trap for cleanup on exit (success or failure)
trap cleanup EXIT

# Check for required tools
check_prerequisites() {
  local missing=()

  if ! python -c "import build" &> /dev/null 2>&1; then
    missing+=("build (install with: pip install build)")
  fi

  if ! command -v twine &> /dev/null; then
    missing+=("twine (install with: pip install twine)")
  fi

  if [ ${#missing[@]} -ne 0 ]; then
    echo "[ERROR] Missing prerequisites:"
    for tool in "${missing[@]}"; do
      echo "  - $tool"
    done
    echo ""
    echo "Install all prerequisites with:"
    echo "  pip install build twine"
    exit 1
  fi
}

check_prerequisites

# 1. Build the package
echo "[1/5] Building package..."
cd "$PROJECT_ROOT"
rm -rf "$DIST_DIR"
python -m build --outdir "$DIST_DIR" 2>&1

# 2. Validate package metadata
echo ""
echo "[2/5] Checking package with twine..."
twine check "$DIST_DIR"/*

# 3. Create clean venv
echo ""
echo "[3/5] Creating clean environment..."
rm -rf "$CLEAN_ENV"
python -m venv "$CLEAN_ENV"
# shellcheck disable=SC1091
source "$CLEAN_ENV/bin/activate"

# 4. Install from local wheel (no index = no network)
echo ""
echo "[4/5] Installing from local wheel..."
# Find the wheel file
WHEEL_FILE=$(find "$DIST_DIR" -name "cogames-*.whl" | head -n 1)
if [ -z "$WHEEL_FILE" ]; then
  echo "[ERROR] No wheel file found in $DIST_DIR"
  exit 1
fi
echo "Installing: $WHEEL_FILE"
pip install "$WHEEL_FILE"

# Also install pytest in the clean environment
pip install pytest

# 5. Run pytest tests
echo ""
echo "[5/5] Running DX QA tests..."
# Copy test files to a temp location since the venv doesn't have the full repo
TEST_TMP=$(mktemp -d)
cp -r "$REPO_ROOT/tests/dx_qa" "$TEST_TMP/"
mkdir -p "$TEST_TMP/tests"
touch "$TEST_TMP/tests/__init__.py"
mv "$TEST_TMP/dx_qa" "$TEST_TMP/tests/"

cd "$TEST_TMP"
pytest tests/dx_qa/ -v --durations=0

echo ""
echo "=== Local DX QA passed ==="
