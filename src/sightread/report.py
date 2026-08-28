"""Report: score calls.jsonl -> results.csv + leaderboard.md (+ flip rates)."""

from __future__ import annotations

import csv
import json
import statistics as stats
from pathlib import Path

from .cost import cost_of
from .pack import Pack
from .scoring import score_call


def _load_calls(calls_file: Path) -> list[dict]:
    by_triple: dict[str, dict] = {}
    for line in calls_file.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            by_triple[f"{rec['model_label']}|{rec['image']}|{rec['run']}"] = rec
    return list(by_triple.values())  # last record per triple wins (resume reruns)


def score_all(pack: Pack, calls_file: Path) -> list[dict]:
    rows = []
    for call in _load_calls(calls_file):
        gt = pack.gt_for(call["image"])
        if gt is None:
            continue
        parsed = pack.module.parse_response(call.get("content")) if call.get("ok") else {}
        cs = score_call(pack.specs, gt, parsed, pack.grounding_traps)
        rows.append({"call": call, "cs": cs, "parsed": parsed})
    return rows


def _field_flip_rate(pack: Pack, rows: list[dict], label: str) -> float | None:
    """Mean per-field flip rate across runs of the same image (stability metric)."""
    groups: dict[tuple, list] = {}
    for r in rows:
        if r["call"]["model_label"] != label or not r["cs"].ok:
            continue
        for spec in pack.specs:
            v = r["parsed"].get(spec.name)
            groups.setdefault((r["call"]["image"], spec.name), []).append(
                json.dumps(v, sort_keys=True, default=str))
    rates = [1 if len(set(vs)) > 1 else 0 for vs in groups.values() if len(vs) > 1]
    return sum(rates) / len(rates) if rates else None


def write_reports(pack: Pack, rows: list[dict], out_dir: str | Path) -> tuple[Path, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    field_names = [s.name for s in pack.specs]

    # ---------------- results.csv
    csv_path = out_dir / "results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["model", "provider", "local", "image", "run", "ok", "attempt",
                    "latency_ms", "called_at_utc", "prompt_tokens", "output_tokens",
                    "cost_usd", "cost_regime", *field_names, "fields_correct",
                    "fields_total", "accuracy", *(f"{s.name}_f1" for s in pack.specs if s.f1),
                    "grounding_flags", "issues"])
        for r in rows:
            c, cs = r["call"], r["cs"]
            usage = c.get("usage") or {}
            cost = cost_of(c.get("provider", ""), usage, c.get("called_at_utc"), c.get("local", False))
            w.writerow([c["model_label"], c.get("provider"), c.get("local", False),
                        c["image"], c["run"], int(c.get("ok", False)), c.get("attempt"),
                        c.get("latency_ms"), c.get("called_at_utc"),
                        usage.get("prompt_tokens", ""), usage.get("completion_tokens", ""),
                        "" if cost["usd"] is None else f"{cost['usd']:.6f}", cost["regime"],
                        *[cs.scores.get(f, "") for f in field_names],
                        cs.correct, cs.total,
                        f"{cs.correct / cs.total:.4f}" if cs.total else "",
                        *[f"{cs.f1s[s.name]:.4f}" if s.name in cs.f1s else ""
                          for s in pack.specs if s.f1],
                        ";".join(cs.grounding_flags), ";".join(cs.issues)])

    # ---------------- leaderboard.md
    by_model: dict[str, list[dict]] = {}
    for r in rows:
        by_model.setdefault(r["call"]["model_label"], []).append(r)

    def msd(vals: list[float]) -> tuple[float, float]:
        vals = [v for v in vals if v == v]  # drop NaN
        if not vals:
            return float("nan"), float("nan")
        # population sd (divide by n) - matches the original benchmark's convention
        return stats.mean(vals), stats.pstdev(vals)

    model_rows = []
    for label, rs in by_model.items():
        ok = [r for r in rs if r["cs"].ok]
        acc = msd([r["cs"].correct / r["cs"].total for r in ok])
        f1_cols = [s.name for s in pack.specs if s.f1]
        f1 = msd([r["cs"].f1s[f] for r in ok for f in f1_cols]) if f1_cols else (float("nan"),)
        cost = [cost_of(r["call"].get("provider", ""), r["call"].get("usage") or {},
                        r["call"].get("called_at_utc"), r["call"].get("local", False))["usd"]
                for r in rs]
        cost = [c for c in cost if c is not None]
        lat = msd([r["call"].get("latency_ms", 0) / 1000 for r in rs])
        model_rows.append({
            "label": label, "provider": rs[0]["call"].get("provider", "?"),
            "calls": f"{len(ok)}/{len(rs)}", "acc": acc, "f1": f1,
            "perfect": sum(1 for r in ok if r["cs"].correct == r["cs"].total),
            "grounding": sum(1 for r in ok if r["cs"].grounding_flags),
            "latency": lat[0], "cost": stats.mean(cost) if cost else 0.0,
            "flip": _field_flip_rate(pack, rows, label),
        })
    model_rows.sort(key=lambda m: -(m["acc"][0] if m["acc"][0] == m["acc"][0] else -1))

    md = [f"# SightRead leaderboard - {pack.name} (v{pack.meta['version']})\n",
          f"Generated from {len(rows)} calls. Accuracy = mean field-level exact match"
          f" over {len(field_names)} fields; F1 = component-level multiset F1.\n",
          "| # | Model | Provider | Field acc (mean±sd) | F1 | Perfect | Grounding fails"
          " | Flip rate | Avg latency | $/call | Calls |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, m in enumerate(model_rows, 1):
        acc, sd = m["acc"]
        f1 = m["f1"][0]
        flip = f"{m['flip'] * 100:.0f}%" if m["flip"] is not None else "-"
        md.append(f"| {i} | `{m['label']}` | {m['provider']} | {acc * 100:.1f}% ± {sd * 100:.1f}% "
                  f"| {f1 * 100:.1f}% | {m['perfect']} | {m['grounding']} | {flip} "
                  f"| {m['latency']:.0f}s | ${m['cost']:.3f} | {m['calls']} |")

    # per-field difficulty (pooled, all models)
    md += ["\n## Hardest fields (pooled)\n",
           "| Field | Correct | Rate |", "|---|---|---|"]
    ok_rows = [r for r in rows if r["cs"].ok]
    field_stats = []
    for spec in pack.specs:
        n_ok = sum(r["cs"].scores.get(spec.name, 0) for r in ok_rows)
        rate = n_ok / (len(ok_rows) or 1)
        field_stats.append((spec.name, n_ok, rate))
    for name, n_ok, rate in sorted(field_stats, key=lambda x: x[2]):
        md.append(f"| {name} | {n_ok}/{len(ok_rows)} | {rate * 100:.1f}% |")

    md_path = out_dir / "leaderboard.md"
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")
    return csv_path, md_path
