"""Build the static leaderboard HTML (space/index.html) from per-call scores.

Usage: python tools/build_space_html.py
Reads leaderboard/results.csv (scores only, no model outputs), writes a
self-contained index.html: zero JS dependencies, zero servers, zero bills.
"""

from __future__ import annotations

import csv
import html
import statistics
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CSV_PATH = REPO / "leaderboard" / "results.csv"
OUT = REPO / "space" / "index.html"

FIELDS = [
    "seat_me_wind", "seat_me_points", "seat_right_wind", "seat_right_points",
    "seat_left_wind", "seat_left_points", "seat_top_wind", "seat_top_points",
    "dora_indicator", "dora_value", "round_wind", "round_num", "tiles_left",
    "room", "hand", "disc_right", "disc_left", "disc_top",
    "call_me", "call_right", "call_left", "call_top",
]

TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SightRead Leaderboard - can your VLM read the board?</title>
<style>
  :root { --ink:#1a1d29; --muted:#6b7280; --line:#e5e7eb; --accent:#4f46e5; --bar:#818cf8; --warn:#dc2626; }
  * { box-sizing: border-box; }
  body { font-family: ui-sans-serif, system-ui, 'Segoe UI', Roboto, sans-serif; color: var(--ink);
         max-width: 1060px; margin: 0 auto; padding: 2.2rem 1.2rem 4rem; line-height: 1.55; }
  h1 { font-size: 1.7rem; margin: 0 0 .3rem; }
  h2 { font-size: 1.15rem; margin: 2.2rem 0 .6rem; }
  .tag { color: var(--muted); font-size: 1.02rem; margin: 0 0 1.2rem; }
  a { color: var(--accent); text-decoration: none; }
  a:hover { text-decoration: underline; }
  .links { margin-bottom: 1.6rem; font-size: .95rem; }
  table { border-collapse: collapse; width: 100%; font-size: .92rem; }
  th, td { border-bottom: 1px solid var(--line); padding: .55rem .7rem; text-align: left; }
  th { color: var(--muted); font-weight: 600; font-size: .8rem; text-transform: uppercase; letter-spacing: .04em; }
  td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
  tr:hover td { background: #f9fafb; }
  .model { font-family: ui-monospace, Consolas, monospace; font-size: .86rem; }
  .rank { color: var(--muted); font-weight: 700; }
  .free { background: #ecfdf5; color: #047857; font-size: .72rem; padding: .1rem .4rem; border-radius: 4px; margin-left: .35rem; }
  .bar-row { display: grid; grid-template-columns: 170px 1fr 64px; gap: .7rem; align-items: center; margin: .28rem 0; font-size: .85rem; }
  .bar-track { background: #f1f2f6; border-radius: 5px; height: 16px; overflow: hidden; }
  .bar-fill { background: var(--bar); height: 100%; border-radius: 5px; }
  .hardest .bar-fill { background: #f87171; }
  .note { color: var(--muted); font-size: .88rem; border-left: 3px solid var(--line); padding-left: .9rem; margin-top: 1.4rem; }
  .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 2.4rem; }
  @media (max-width: 820px) { .cols { grid-template-columns: 1fr; } }
  footer { margin-top: 3rem; color: var(--muted); font-size: .82rem; }
</style>
</head>
<body>
<h1><img src="logo.png" alt="SightRead logo" style="width:64px;height:64px;border-radius:14px;vertical-align:-14px;margin-right:.55rem;"> SightRead Leaderboard</h1>
<p class="tag">Can a vision-language model <em>read the board</em> at first sight? Exact game-state
extraction from screenshots &mdash; 22 fields per state, scored exactly. Not play; <strong>see</strong>.</p>
<p class="links">
  <a href="https://github.com/AnsteinHuynh/sightread-bench">GitHub</a> &nbsp;·&nbsp;
  <a href="https://huggingface.co/datasets/sightread-bench/mahjong-v0.1">Dataset</a> &nbsp;·&nbsp;
  <a href="https://pypi.org/project/sightread-bench">pip install sightread-bench</a>
</p>

<h2>Mahjong pack v0.1 &mdash; 5 models &times; 6 screenshots &times; 3 runs</h2>
<table>
<thead><tr>
  <th>#</th><th>Model</th><th class="num">Field acc (mean&plusmn;sd)</th><th class="num">Hand F1</th>
  <th class="num">Perfect</th><th class="num">Grounding fails</th><th class="num">Flip rate</th>
  <th class="num">Latency</th><th class="num">$/call</th><th class="num">Calls</th>
</tr></thead>
<tbody>
__ROWS__
</tbody>
</table>

<div class="cols">
  <div>
    <h2>Hardest fields (pooled)</h2>
    __FIELD_BARS__
    <p class="note">Exact-match rate per field over all models. The bottom of this chart is the
    research: <strong>seat winds flip between runs while seat points score ~100%</strong> &mdash;
    models read numbers fine but fail at <em>spatial rotation</em> (which badge belongs to which seat).
    Populated discard piles are unsolved for every model.</p>
  </div>
  <div>
    <h2>What makes this different</h2>
    <p class="note"><strong>Grounding fails</strong> = the model echoed the example hand embedded in
    the prompt (which matches NO screenshot) instead of reading the image &mdash; a per-model
    honesty signal.</p>
    <p class="note"><strong>Flip rate</strong> = share of model/image/field answers that changed
    between identical runs: pure instability, rarely measured anywhere.</p>
    <p class="note"><strong>Costs</strong> are historical per-call averages from the original run.
    No models were re-run to build this page. A <strong>free local model</strong> holds the best
    hand-reading score (F1 95.2%).</p>
  </div>
</div>

<footer>Generated by the SightRead pipeline &middot; MIT &middot; scores only, raw model outputs are never published</footer>
</body>
</html>
"""


def main() -> int:
    with CSV_PATH.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["ok"] = int(r["ok"])
        r["local"] = r["local"] in ("True", "true", "1")
        r["_lat"] = float(r["latency_ms"] or 0)
        r["_cost"] = float(r["cost_usd"]) if r["cost_usd"] else 0.0
        r["_acc"] = float(r["accuracy"]) if r["ok"] else None

    by_model: dict[str, list[dict]] = {}
    for r in rows:
        by_model.setdefault(r["model"], []).append(r)

    model_rows = []
    for model, rs in by_model.items():
        okr = [r for r in rs if r["ok"]]
        accs = [r["_acc"] for r in okr]
        f1 = statistics.mean(float(r["hand_f1"]) for r in okr) if okr else 0.0
        perfect = sum(1 for r in okr if int(r["fields_correct"]) == int(r["fields_total"]))
        grounding = sum(1 for r in okr if r["grounding_flags"].strip())
        flips, cells = 0, 0
        cells_by_key: dict[tuple, set] = {}
        for r in okr:
            for f in FIELDS:
                cells_by_key.setdefault((r["image"], f), set()).add(r[f])
        for _, vals in cells_by_key.items():
            if len(vals) > 1:
                flips += 1
            cells += 1
        flip = flips / cells if cells else 0.0
        mean_acc = statistics.mean(accs) if accs else 0.0
        sd = statistics.pstdev(accs) if len(accs) > 1 else 0.0
        model_rows.append({
            "model": model, "provider": rs[0]["provider"], "local": rs[0]["local"],
            "acc": mean_acc, "sd": sd, "f1": f1, "perfect": perfect,
            "grounding": grounding, "flip": flip,
            "lat": statistics.mean(r["_lat"] for r in rs) / 1000,
            "cost": statistics.mean(r["_cost"] for r in rs),
            "calls": f"{len(okr)}/{len(rs)}",
        })
    model_rows.sort(key=lambda m: -m["acc"])

    trs = []
    for i, m in enumerate(model_rows, 1):
        free = ' <span class="free">free GPU</span>' if m["local"] else ""
        trs.append(
            f'<tr><td class="rank">{i}</td>'
            f'<td class="model">{html.escape(m["model"])}{free}</td>'
            f'<td class="num"><strong>{m["acc"] * 100:.1f}%</strong> ± {m["sd"] * 100:.1f}%</td>'
            f'<td class="num">{m["f1"] * 100:.1f}%</td>'
            f'<td class="num">{m["perfect"]}</td>'
            f'<td class="num" style="{"color:var(--warn)" if m["grounding"] else ""}">{m["grounding"]}</td>'
            f'<td class="num">{m["flip"] * 100:.0f}%</td>'
            f'<td class="num">{m["lat"]:.0f}s</td>'
            f'<td class="num">${m["cost"]:.3f}</td>'
            f'<td class="num">{m["calls"]}</td></tr>')

    ok_rows = [r for r in rows if r["ok"]]
    rates = sorted(((f, statistics.mean(int(r[f]) for r in ok_rows)) for f in FIELDS), key=lambda x: x[1])
    bars = []
    for f, rate in rates:
        bars.append(
            f'<div class="bar-row{" hardest" if rate < 0.5 else ""}">'
            f'<span>{html.escape(f)}</span>'
            f'<span class="bar-track"><span class="bar-fill" style="width:{rate * 100:.0f}%"></span></span>'
            f'<span class="num">{rate * 100:.1f}%</span></div>')

    html_out = TEMPLATE.replace("__ROWS__", "\n".join(trs)).replace("__FIELD_BARS__", "\n".join(bars))
    OUT.write_text(html_out, encoding="utf-8")
    print(f"wrote {OUT} ({len(model_rows)} models, {len(rows)} calls)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
