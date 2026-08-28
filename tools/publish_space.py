"""Publish the static leaderboard Space to HuggingFace.

Usage: python tools/publish_space.py
Requires HF_TOKEN in the environment (or an existing `hf auth login`).
Static Spaces are free for everyone - no plan, no server, no bill.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SPACE_DIR = REPO_ROOT / "space"
SPACE_ID = "sightread-bench/leaderboard"


def main() -> int:
    from huggingface_hub import HfApi

    # regenerate index.html from the latest committed scores
    subprocess.run([sys.executable, str(REPO_ROOT / "tools" / "build_space_html.py")], check=True)

    api = HfApi()
    api.create_repo(SPACE_ID, repo_type="space", space_sdk="static",
                    private=False, exist_ok=True)
    api.upload_folder(folder_path=str(SPACE_DIR), repo_id=SPACE_ID, repo_type="space")
    print(f"published -> https://huggingface.co/spaces/{SPACE_ID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
