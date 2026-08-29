"""sightread CLI: check / run / score / import-answers."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .pack import check_pack, load_pack
from .report import score_all, write_reports
from .runner import load_env_file, load_models, run_pack


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sightread", description=__doc__)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("check", help="validate a pack (schema, GT completeness, images)")
    p.add_argument("--pack", required=True)

    p = sub.add_parser("run", help="send prompts+images to models (resume-safe)")
    p.add_argument("--pack", required=True)
    p.add_argument("--models", required=True, help="models.yaml (see models.example.yaml)")
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--out", default="results")

    p = sub.add_parser("score", help="score calls.jsonl -> results.csv + leaderboard.md")
    p.add_argument("--pack", required=True)
    p.add_argument("--calls", default="results/calls.jsonl")
    p.add_argument("--out", default="results")

    p = sub.add_parser("import-answers", help="build gt/*.json via the pack's importer")
    p.add_argument("--pack", required=True)
    p.add_argument("--answers", required=True, help="hand-verified answers file")

    args = ap.parse_args(argv)

    if args.cmd == "check":
        pack = load_pack(args.pack)
        problems = check_pack(pack)
        print(f"pack '{pack.name}' v{pack.meta['version']}: "
              f"{len(pack.specs)} fields, {len(pack.gt)} GT states, {len(pack.images)} images")
        if problems:
            print("\n".join(f"  ! {p_}" for p_ in problems))
            return 1
        print("  all checks passed")
        return 0

    if args.cmd == "run":
        load_env_file()  # repo-root .env if present (real env vars win)
        pack = load_pack(args.pack)
        models = load_models(args.models)
        calls = run_pack(pack, models, args.out, runs=args.runs)
        print(f"calls written: {calls}")
        return 0

    if args.cmd == "score":
        pack = load_pack(args.pack)
        rows = score_all(pack, Path(args.calls))
        csv_path, md_path = write_reports(pack, rows, args.out)
        print(f"wrote {csv_path} and {md_path} ({len(rows)} calls)")
        return 0

    if args.cmd == "import-answers":
        pack = load_pack(args.pack)
        if not hasattr(pack.module, "build_ground_truth"):
            print(f"pack '{pack.name}' has no build_ground_truth importer", file=sys.stderr)
            return 2
        gt = pack.module.build_ground_truth(Path(args.answers).read_text(encoding="utf-8"))
        gt_dir = pack.path / "gt"
        gt_dir.mkdir(exist_ok=True)
        for stem, state in gt.items():
            (gt_dir / f"{Path(stem).stem}.json").write_text(
                __import__("json").dumps(state, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8")
        print(f"wrote {len(gt)} GT files to {gt_dir}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
