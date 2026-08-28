#!/usr/bin/env bash
# ============================================================
#  SightRead updater (macOS / Linux)
#  Pulls the latest code and refreshes the venv installation.
#  Run ./install.sh first if you have not installed yet.
# ============================================================
set -euo pipefail
cd "$(dirname "$0")"

echo "=== SightRead updater ==="
echo

if [ ! -f venv/bin/activate ]; then
    echo "[X] No venv/ found in this folder."
    echo "    Run ./install.sh first, then ./update.sh."
    exit 1
fi
if ! command -v git >/dev/null 2>&1; then
    echo "[X] git not found."
    echo "    If you installed from a ZIP download, there is nothing to update"
    echo "    via git - just download the ZIP again and unpack it over this folder."
    exit 1
fi

echo "[1/3] Pulling latest code ..."
git pull --ff-only
echo

echo "[2/3] Refreshing the installation ..."
# shellcheck source=/dev/null
source venv/bin/activate
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -e .
echo

echo "[3/3] Verifying ..."
sightread --version

echo
echo "=== Updated! ==="
echo
echo "Code pulled and venv refreshed. Nothing else to do."
