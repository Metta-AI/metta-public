#!/bin/bash
# DX QA CI Container Entrypoint
#
# This script runs inside the Docker container during CI.
# It expects the cogames wheel to be mounted at /dist.
#
set -e

echo "=== cogames CI DX QA ==="
echo "Python version: $(python --version)"
echo ""

# Check that wheel exists
if ! ls /dist/cogames-*.whl 1> /dev/null 2>&1; then
  echo "[ERROR] No cogames wheel found at /dist/"
  echo "Make sure to mount the dist directory: docker run -v \$(pwd)/dist:/dist ..."
  exit 1
fi

# Install the wheel artifact
echo "[1/3] Installing cogames from wheel..."
WHEEL_FILE=$(ls /dist/cogames-*.whl | head -n 1)
echo "Found wheel: $WHEEL_FILE"
pip install "$WHEEL_FILE"

# Install pytest
echo ""
echo "[2/3] Installing pytest..."
pip install pytest

# Run pytest tests
echo ""
echo "[3/3] Running DX QA tests..."
cd /dx-qa
pytest tests/dx_qa/ -v --durations=0

echo ""
echo "=== CI DX QA passed ==="
