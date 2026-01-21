#!/bin/sh
set -eu
PROFILE_ADDITION=""
NON_INTERACTIVE_ADDITION=""
NO_CHECK_STATUS_ADDITION=""
INSTALL_CUDA_EXTRAS="0"
while [ $# -gt 0 ]; do
  case "$1" in
    --profile)
      if [ $# -lt 2 ]; then
        echo "Error: --profile requires an argument"
        exit 1
      fi
      PROFILE_ADDITION="--profile=$2"
      shift 2
      ;;
    --non-interactive)
      NON_INTERACTIVE_ADDITION="--non-interactive"
      shift
      ;;
    --no-check-status)
      NO_CHECK_STATUS_ADDITION="--no-check-status"
      shift
      ;;
    --with-cuda-extras)
      INSTALL_CUDA_EXTRAS="1"
      shift
      ;;
    --help | -h)
      echo "Usage: $0 [OPTIONS]"
      echo ""
      echo "This script:"
      echo "  1. Installs uv (if needed)"
      echo "  2. Syncs Python dependencies"
      echo "  3. Configures Metta for your profile"
      echo "  4. Installs components (including bootstrap deps)"
      echo ""
      echo "Options:"
      echo "  --profile PROFILE      Set user profile (external, cloud, or softmax)"
      echo "                         If not specified, runs interactive configuration"
      echo "  --non-interactive      Run in non-interactive mode (no prompts)"
      echo "  --no-check-status      Skip status check after installation"
      echo "  --with-cuda-extras     Install optional CUDA extras (flash-attn/causal-conv1d)"
      echo "  -h, --help             Show this help message"
      echo ""
      echo "Examples:"
      echo "  $0                     # Interactive setup"

      echo "  $0 --profile softmax   # Setup for Softmax employee"
      echo "  $0 --with-cuda-extras  # Also install flash-attn/causal-conv1d (Linux + CUDA)"
      exit 0
      ;;
    *)
      echo "Unknown option: $1"
      echo "Use '$0 --help' for usage information"
      exit 1
      ;;
  esac
done

check_cmd() {
  command -v "$1" > /dev/null 2>&1
  return $?
}

# Timing helpers
INSTALL_START=$(date +%s)
STEP_TIMES=""
step_start() {
  STEP_NAME="$1"
  STEP_START=$(date +%s)
  echo "▶ $STEP_NAME"
}
step_end() {
  STEP_END=$(date +%s)
  STEP_ELAPSED=$((STEP_END - STEP_START))
  STEP_TIMES="${STEP_TIMES}${STEP_ELAPSED}s  ${STEP_NAME}\n"
  echo "  ✓ $STEP_NAME completed in ${STEP_ELAPSED}s"
}

echo "Welcome to Metta!"

# Install uv if not present
if ! check_cmd uv; then
  # Detect uv binaries that exist but aren't on PATH
  for dir in "$HOME/.local/bin" "$HOME/.cargo/bin"; do
    if [ -x "$dir/uv" ]; then
      echo "uv found at $dir but it is not in your PATH."
      echo "Add this to your shell profile and re-run ./install.sh:"
      echo "  export PATH=\"$dir:\$PATH\""
      exit 1
    fi
  done

  echo "Installing uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh

  # Source env files if they exist (uv installer creates these)
  [ -f "$HOME/.local/bin/env" ] && . "$HOME/.local/bin/env"
  [ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"

  if ! check_cmd uv; then
    echo "Error: Failed to install uv. Please install it manually from https://github.com/astral-sh/uv"
    exit 1
  fi
  echo "uv installed successfully"
fi

# Install bootstrap dependencies (bazel, nimby, nim, git, g++) BEFORE uv sync
# This ensures uv sync can build packages like mettagrid that require these tools
step_start "Bootstrap (bazel, nim, nimby)"
# Use --no-sync so we don't attempt a dependency sync before Bazel/Nim/Nimby exist
uv run --no-sync python -m metta.setup.components.system_packages.bootstrap $NON_INTERACTIVE_ADDITION
step_end

step_start "uv sync"
uv sync
step_end

step_start "metta install"
uv run python -m metta.setup.metta_cli install $PROFILE_ADDITION $NON_INTERACTIVE_ADDITION $NO_CHECK_STATUS_ADDITION
step_end
if [ "$INSTALL_CUDA_EXTRAS" = "1" ]; then
  if [ "$(uname -s)" = "Linux" ]; then
    uv run python scripts/install_cuda_extras.py --quiet || true
  else
    echo "CUDA extras requested but host is not Linux; skipping."
  fi
fi

INSTALL_END=$(date +%s)
INSTALL_TOTAL=$((INSTALL_END - INSTALL_START))
echo "\n===================="
echo "Setup complete in ${INSTALL_TOTAL}s"
echo "--------------------"
printf "$STEP_TIMES"
echo "====================\n"

if ! check_cmd metta; then
  echo "To start using metta, ensure ~/.local/bin is in your PATH:"
  echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
  echo ""
  echo "Add this to your shell profile (~/.bashrc, ~/.zshrc, etc.) to make it permanent."
fi
