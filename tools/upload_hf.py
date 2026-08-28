"""Upload a SightRead pack (GT + prompt + spec) to HuggingFace as a dataset.

Usage:  python tools/upload_hf.py packs/<game> [org/name]

The dataset repo id defaults to sightread-bench/<game>-v<major>.<minor>,
derived from the pack's pack.yaml (e.g. packs/chess ->
sightread-bench/chess-v0.1). Requires `huggingface-cli login` to have been
run on this machine (the token stays in your user profile and never passes
through chat). Safety: refuses to upload any image file.

Uploaded per pack: pack.yaml, the pack's prompt, DATASET_CARD.md (as
README.md) and gt/*.json — never the screenshots.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
HF_ORG = "sightread-bench"
FORBIDDEN_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def default_repo_id(meta: dict) -> str:
    version = str(meta["version"]).split(".")
    return f"{HF_ORG}/{meta['game']}-v{version[0]}.{version[1]}"


def stage_pack(pack_dir: Path, staging: Path) -> None:
    """Copy the publishable set of a pack into staging (pack.yaml, prompt,
    DATASET_CARD.md as README.md, gt/*.json). Never images."""
    meta_file = pack_dir / "pack.yaml"
    if not meta_file.exists():
        raise SystemExit(f"not a pack directory (no pack.yaml): {pack_dir}")
    meta = yaml.safe_load(meta_file.read_text(encoding="utf-8"))

    staging.mkdir(parents=True, exist_ok=True)
    (staging / "pack.yaml").write_bytes(meta_file.read_bytes())
    prompt = pack_dir / meta.get("prompt", "prompt.md")
    if not prompt.exists():
        raise SystemExit(f"pack prompt not found: {prompt}")
    (staging / "prompt.md").write_bytes(prompt.read_bytes())

    card = pack_dir / "DATASET_CARD.md"
    if not card.exists():
        raise SystemExit(f"missing DATASET_CARD.md in {pack_dir} - every published "
                         "pack needs a dataset card")
    (staging / "README.md").write_bytes(card.read_bytes())

    gt_src = pack_dir / meta.get("gt_dir", "gt")
    gt_dst = staging / "gt"
    gt_dst.mkdir()
    gt_files = sorted(gt_src.glob("*.json"))
    if not gt_files:
        raise SystemExit(f"no gt/*.json found in {gt_src} - refusing to upload an empty pack")
    for f in gt_files:
        (gt_dst / f.name).write_bytes(f.read_bytes())


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: python tools/upload_hf.py packs/<game> [org/name]",
              file=sys.stderr)
        return 2
    pack_dir = Path(argv[0])
    repo_id = argv[1] if len(argv) > 1 else None

    staging = Path(tempfile.mkdtemp(prefix="sightread-hf-"))
    try:
        stage_pack(pack_dir, staging)

        offenders = [p.name for p in staging.rglob("*")
                     if p.is_file() and p.suffix.lower() in FORBIDDEN_SUFFIXES]
        if offenders:
            print(f"REFUSING: image files staged: {offenders}", file=sys.stderr)
            return 2

        if repo_id is None:
            meta = yaml.safe_load((pack_dir / "pack.yaml").read_text(encoding="utf-8"))
            repo_id = default_repo_id(meta)

        from huggingface_hub import HfApi

        api = HfApi()  # picks up the token stored by `huggingface-cli login`
        api.create_repo(repo_id, repo_type="dataset", exist_ok=True)
        api.upload_folder(folder_path=str(staging), repo_id=repo_id,
                          repo_type="dataset")
        print(f"uploaded -> https://huggingface.co/datasets/{repo_id}")
        return 0
    finally:
        shutil.rmtree(staging, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
