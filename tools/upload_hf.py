"""Upload the mahjong pack (GT + prompt + spec) to HuggingFace as a dataset.

Usage:  python tools/upload_hf.py [org/name]

Default repo: sightread-bench/mahjong-v0.1. Requires `huggingface-cli login`
to have been run on this machine (the token stays in your user profile and
never passes through chat). Safety: refuses to upload any image file.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPO = "sightread-bench/mahjong-v0.1"
FORBIDDEN_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
COPY = [("packs/mahjong/pack.yaml", "pack.yaml"),
        ("packs/mahjong/prompt.md", "prompt.md"),
        ("packs/mahjong/DATASET_CARD.md", "README.md")]


def main(repo_id: str) -> int:
    from huggingface_hub import HfApi

    staging = Path(tempfile.mkdtemp(prefix="sightread-hf-"))
    try:
        for src, dst in COPY:
            (staging / dst).write_bytes((REPO_ROOT / src).read_bytes())
        gt_src = REPO_ROOT / "packs" / "mahjong" / "gt"
        gt_dst = staging / "gt"
        gt_dst.mkdir()
        for f in sorted(gt_src.glob("*.json")):
            (gt_dst / f.name).write_bytes(f.read_bytes())

        offenders = [p.name for p in staging.rglob("*")
                     if p.is_file() and p.suffix.lower() in FORBIDDEN_SUFFIXES]
        if offenders:
            print(f"REFUSING: image files staged: {offenders}", file=sys.stderr)
            return 2

        api = HfApi()  # picks up the token stored by `huggingface-cli login`
        api.create_repo(repo_id, repo_type="dataset", exist_ok=True)
        api.upload_folder(folder_path=str(staging), repo_id=repo_id,
                          repo_type="dataset")
        print(f"uploaded -> https://huggingface.co/datasets/{repo_id}")
        return 0
    finally:
        shutil.rmtree(staging, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_REPO))
