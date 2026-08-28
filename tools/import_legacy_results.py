"""Import the original mahjong benchmark's calls.jsonl into SightRead format.

The legacy schema is a superset of the new one; this normalizes provider
naming and flags local (free GPU) models. Extra legacy keys pass through
untouched. Dedup (last record per model|image|run wins) happens at scoring.

Usage: python tools/import_legacy_results.py <legacy_calls.jsonl> [out_calls.jsonl]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

LOCAL_MARKERS = ("local", "qwenl", "llama")


def is_local(rec: dict) -> bool:
    hay = f"{rec.get('provider', '')} {rec.get('model_label', '')}".lower()
    return any(m in hay for m in LOCAL_MARKERS)


def main(src: str, dst: str) -> int:
    records = [json.loads(l) for l in Path(src).read_text(encoding="utf-8").splitlines() if l.strip()]
    out = []
    for r in records:
        r["local"] = is_local(r)
        out.append(json.dumps(r, ensure_ascii=False))
    dst_path = Path(dst)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"imported {len(out)} records -> {dst_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
