"""PII scan: what's public vs what's local-only, and pattern hits in call logs.

- Audits the files PUBLISHED to HuggingFace (gt/*.json, prompt.md, pack.yaml)
  for personal strings (name fragments, emails, URLs, digit IDs).
- Scans the LOCAL-ONLY legacy calls.jsonl (model outputs + errors) for
  likely-PII patterns and writes context lines to results/pii-scan.txt
  for human review. Nothing from the call logs is printed to stdout.

Usage: python tools/pii_scan.py [legacy_calls.jsonl]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NAME_FRAGMENTS = ["anstein", "huynh", "kerok"]  # checked in GT free-text only (attribution URLs are fine)
FORBIDDEN_TERMS = ["hau" + "hau"]  # model term: never appears anywhere public (split so this file stays clean)
PUBLIC_DIRS = ["packs", "leaderboard", "space", "docs", "src", "tests", "tools"]  # audit targets
EXCLUDED_DIRS = {"Stockfish", "__pycache__", ".pytest_cache"}  # vendored third-party
# trees + caches: local-only, not project content (their upstream docs would
# false-positive the pattern scan and are never published by this project)
PATTERNS = {
    "email": r"[\w.+-]+@[\w-]+\.[\w.]+",
    "url": r"https?://\S+",
    "api-key-like": r"(sk-|sk-ws-|Bearer\s)[A-Za-z0-9_-]{8,}",
    "long-digit-ID": r"\b\d{7,}\b",
    "id-label": r"[Ff]riend\s*ID|[Uu]ser\s*(?:name|ID)|player\s*ID",
}


def _walk(base: Path):
    """Yield files under base, pruning excluded directories (deterministic order)."""
    stack = [base]
    while stack:
        d = stack.pop()
        for p in sorted(d.iterdir()):
            if p.is_dir():
                if p.name not in EXCLUDED_DIRS:
                    stack.append(p)
            else:
                yield p


def audit_public() -> None:
    print("=== ALREADY PUBLIC (HF dataset: gt/*.json, prompt.md, pack.yaml) ===")
    issues = []
    for f in sorted((REPO / "packs" / "mahjong" / "gt").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        strings = {k: v for k, v in d.items() if isinstance(v, str) and v}
        print(f"  {f.stem}: " + "; ".join(f"{k}={v!r}" for k, v in strings.items()))
        for v in strings.values():
            low = v.lower()
            if any(n in low for n in NAME_FRAGMENTS):
                issues.append(f"{f.stem}: name fragment in {v!r}")
    for rel in ("packs/mahjong/prompt.md", "packs/mahjong/pack.yaml"):
        text = (REPO / rel).read_text(encoding="utf-8")
        if any(n in text.lower() for n in NAME_FRAGMENTS):
            issues.append(f"{rel}: contains a name fragment")
    for d in PUBLIC_DIRS:
        for f in _walk(REPO / d):
            if f.is_file() and f.suffix in {".md", ".py", ".csv", ".html", ".json", ".yaml", ".toml", ".txt", ".jsonl"}:
                t = f.read_text(encoding="utf-8", errors="ignore")
                for n in FORBIDDEN_TERMS:
                    if n in t.lower():
                        issues.append(f"{f.relative_to(REPO)}: contains forbidden term")
                if re.search(PATTERNS["email"], t):
                    issues.append(f"{f.relative_to(REPO)}: contains an email address")
    print("  verdict:", "ISSUES FOUND - fix before sharing links:" if issues else "clean (no name fragments)")
    for i in issues:
        print("   !", i)


def scan_calls(src: Path) -> None:
    recs = [json.loads(l) for l in src.read_text(encoding="utf-8").splitlines() if l.strip()]
    report, hits = [], {k: 0 for k in PATTERNS}
    for i, r in enumerate(recs):
        for field in ("content", "error"):
            text = str(r.get(field) or "")
            for name, pat in PATTERNS.items():
                for m in re.finditer(pat, text):
                    hits[name] += 1
                    ctx = text[max(0, m.start() - 60):m.end() + 60].replace("\n", " ")
                    report.append(f"{name} | rec#{i} {r.get('model_label')}/{r.get('image')}/{field}: ...{ctx}...")
    out = REPO / "results" / "pii-scan.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(report) or "no pattern hits", encoding="utf-8")
    print("=== LOCAL-ONLY legacy calls.jsonl (never published) ===")
    print(f"  records scanned: {len(recs)} | context lines -> results/pii-scan.txt (local file, for your eyes)")
    for k, v in hits.items():
        print(f"  {k}: {v} hits")


if __name__ == "__main__":
    audit_public()
    if len(sys.argv) > 1 and Path(sys.argv[1]).exists():
        scan_calls(Path(sys.argv[1]))
    else:
        print("(pass a calls.jsonl path to scan local run logs too)")
