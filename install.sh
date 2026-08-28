#!/usr/bin/env bash
# ============================================================
#  SightRead automatic installer (macOS / Linux)
#  Creates an isolated Python environment in venv/ inside this
#  folder and installs SightRead into it. Nothing outside this
#  folder is installed or modified.
# ============================================================
set -euo pipefail
cd "$(dirname "$0")"

echo "=== SightRead installer ==="
echo

# --- 1/4 Find a usable Python 3 ---
if ! command -v python3 >/dev/null 2>&1; then
    echo "[X] python3 not found."
    echo "    Install Python 3.11 or newer from https://www.python.org/downloads/"
    echo "    and run this script again."
    exit 1
fi
echo "[1/4] Found $(python3 --version) - needs 3.11+"
echo

# --- 2/4 Create the isolated environment ---
if [ ! -d venv ]; then
    echo "[2/4] Creating isolated environment in venv/ ..."
    python3 -m venv venv
else
    echo "[2/4] Reusing existing venv/"
fi
# shellcheck source=/dev/null
source venv/bin/activate
echo

# --- 3/4 Install ---
echo "[3/4] Installing SightRead - downloads a few small packages only ..."
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -e .
echo

# --- 4/4 Verify ---
echo "[4/4] Verifying ..."
sightread --version

echo
echo "=== Done! ==="
echo
echo "SightRead is installed inside venv/ - nothing else on your"
echo "system was changed. To use it later, cd into this folder and run:"
echo
echo "    source venv/bin/activate"
echo "    sightread check --pack packs/mahjong"
echo
echo "On a fresh clone you will see a note that screenshots are"
echo "missing - that is normal, they are never distributed."
echo "See README.md, section \"Your first command\"."
