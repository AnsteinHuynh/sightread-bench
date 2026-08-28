"""Build the static leaderboard HTML (space/index.html) from per-game scores.

Usage: python tools/build_space_html.py
Reads leaderboard/<game>/results.csv (scores only, no model outputs) for every
game that also has a packs/<game>/pack.yaml, and writes a self-contained
index.html: zero JS dependencies, zero servers, zero bills. Sections are
data-driven: a game appears on the page the moment its CSV lands; field names,
F1 columns and per-field charts all come from pack.yaml, never hardcoded.
"""

from __future__ import annotations

import csv
import html
import statistics
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
LEADERBOARD = REPO / "leaderboard"
PACKS = REPO / "packs"
OUT = REPO / "space" / "index.html"

# Editorial copy per game (presentation concern, not data). Games without an
# entry here get DEFAULT_NOTE.
NOTES = {
    "mahjong":
        "The bottom of mahjong's chart is the research: <strong>seat winds flip "
        "between runs while seat points score ~100%</strong> &mdash; models read "
        "numbers fine but fail at <em>spatial rotation</em> (which badge belongs "
        "to which seat). Populated discard piles are unsolved for every model.",
    "chess":
        "Chess positions are <strong>procedurally generated</strong> "
        "(tools/render_chess.py), so no image matches a memorized standard "
        "position &mdash; and the example embedded in the prompt IS the standard "
        "starting position, matching no image. A model whose "
        "<code>occupied_squares</code> equals it echoed training data instead of "
        "reading the board.",
}
DEFAULT_NOTE = ("Per-field exact-match rates pooled over all models. The bottom "
                "of each chart is where perception breaks; exact scoring makes "
                "the failure modes visible instead of averaged away.")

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
  h3 { font-size: 1rem; margin: 1.6rem 0 .6rem; }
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
  code { font-family: ui-monospace, Consolas, monospace; font-size: .86em; }
</style>
</head>
<body>
<h1><img src="logo.png" alt="SightRead logo" style="width:64px;height:64px;border-radius:14px;vertical-align:-14px;margin-right:.55rem;"> SightRead Leaderboard</h1>
<p class="tag">Can a vision-language model <em>read the board</em> at first sight? Exact game-state
extraction from screenshots &mdash; every seat, tile and piece, scored field-by-field. Not play; <strong>see</strong>.</p>
<p class="links">
  <a href="https://github.com/AnsteinHuynh/sightread-bench">GitHub</a> &nbsp;·&nbsp;
__LINKS__
  <a href="https://pypi.org/project/sightread-bench">pip install sightread-bench</a>
</p>

__SECTIONS__

<div class="cols">
  <div>
    <h3>What makes this different</h3>
    <p class="note"><strong>Grounding fails</strong> = the model echoed the example state embedded
    in the prompt (which matches NO screenshot) instead of reading the image &mdash; a per-model
    honesty signal.</p>
    <p class="note"><strong>Flip rate</strong> = share of model/image/field answers that changed
    between identical runs: pure instability, rarely measured anywhere.</p>
  </div>
  <div>
    <h3>About the numbers</h3>
    <p class="note"><strong>Costs</strong> are historical per-call averages from the original run.
    No models were re-run to build this page. A <strong>free local model</strong> holds the best
    hand-reading score (F1 95.2%).</p>
    <p class="note">Field accuracy is exact match per field, averaged over states and runs
    (&plusmn; population sd). Raw model outputs are never published &mdash; only aggregates.</p>
  </div>
</div>

<footer>Generated by the SightRead pipeline &middot; MIT &middot; scores only, raw model outputs are never published</footer>
</body>
</html>
"""

SECTION_TEMPLATE = """<h2 id="{gid}">{title} pack v{ver} &mdash; {models} models &times; {images} screenshots &times; {calls} calls</h2>
<table>
<thead><tr>
  <th>#</th><th>Model</th><th class="num">Field acc (mean&plusmn;sd)</th>{f1_head}<th class="num">Perfect</th><th class="num">Grounding fails</th><th class="num">Flip rate</th><th class="num">Latency</th><th class="num">$/call</th><th class="num">Calls</th>
</tr></thead>
<tbody>
{rows}
</tbody>
</table>

<div class="cols">
  <div>
    <h3>Hardest fields (pooled)</h3>
    {bars}
    <p class="note">Exact-match rate per field over all models; red bars are fields no model
    reads reliably.</p>
  </div>
  <div>
    <h3>Notes on {title}</h3>
    <p class="note">{note}</p>
  </div>
</div>
"""


def load_pack_meta(game: str) -> dict | None:
    """Read packs/<game>/pack.yaml: version, field names, which fields carry F1."""
    meta_file = PACKS / game / "pack.yaml"
    if not meta_file.exists():
        return None
    meta = yaml.safe_load(meta_file.read_text(encoding="utf-8"))
    fields = [f["name"] for f in meta["fields"]]
    f1_fields = [f["name"] for f in meta["fields"] if f.get("f1")]
    return {"game": game, "version": str(meta["version"]), "fields": fields,
            "f1_fields": f1_fields}


def short_version(version: str) -> str:
    parts = version.split(".")
    return ".".join(parts[:2])


def discover_sections() -> list[dict]:
    """Every leaderboard/<game>/results.csv with a matching pack becomes a section."""
    sections = []
    if not LEADERBOARD.exists():
        return sections
    for csv_path in sorted(LEADERBOARD.glob("*/results.csv")):
        game = csv_path.parent.name
        meta = load_pack_meta(game)
        if meta is None:
            print(f"skipping {game}: no packs/{game}/pack.yaml", file=sys.stderr)
            continue
        with csv_path.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        if not rows:
            print(f"skipping {game}: empty results.csv", file=sys.stderr)
            continue
        missing = [f for f in meta["fields"] if f not in rows[0]]
        if missing:
            print(f"warning {game}: CSV missing field columns {missing}", file=sys.stderr)
            meta["fields"] = [f for f in meta["fields"] if f in rows[0]]
        sections.append({"meta": meta, "rows": rows})
    return sections


def compute_model_rows(rows: list[dict], fields: list[str], f1_fields: list[str]) -> list[dict]:
    """Per-model aggregates. Same math as the original single-game page."""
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
        if f1_fields:
            f1_vals = [float(r[f"{f}_f1"]) for r in okr for f in f1_fields
                       if r.get(f"{f}_f1", "") != ""]
            f1 = statistics.mean(f1_vals) if f1_vals else 0.0
        else:
            f1 = None
        perfect = sum(1 for r in okr if int(r["fields_correct"]) == int(r["fields_total"]))
        grounding = sum(1 for r in okr if r["grounding_flags"].strip())
        flips, cells = 0, 0
        cells_by_key: dict[tuple, set] = {}
        for r in okr:
            for f in fields:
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
    return model_rows


def render_model_rows(model_rows: list[dict]) -> list[str]:
    trs = []
    for i, m in enumerate(model_rows, 1):
        free = ' <span class="free">free GPU</span>' if m["local"] else ""
        f1_cell = (f'<td class="num">{m["f1"] * 100:.1f}%</td>'
                   if m["f1"] is not None else "")
        trs.append(
            f'<tr><td class="rank">{i}</td>'
            f'<td class="model">{html.escape(m["model"])}{free}</td>'
            f'<td class="num"><strong>{m["acc"] * 100:.1f}%</strong> ± {m["sd"] * 100:.1f}%</td>'
            f'{f1_cell}'
            f'<td class="num">{m["perfect"]}</td>'
            f'<td class="num" style="{"color:var(--warn)" if m["grounding"] else ""}">{m["grounding"]}</td>'
            f'<td class="num">{m["flip"] * 100:.0f}%</td>'
            f'<td class="num">{m["lat"]:.0f}s</td>'
            f'<td class="num">${m["cost"]:.3f}</td>'
            f'<td class="num">{m["calls"]}</td></tr>')
    return trs


def render_field_bars(rows: list[dict], fields: list[str]) -> list[str]:
    ok_rows = [r for r in rows if int(r["ok"])]
    if not ok_rows:
        return ["<p class=\"note\">No successful calls yet.</p>"]
    rates = sorted(((f, statistics.mean(int(r[f]) for r in ok_rows)) for f in fields),
                   key=lambda x: x[1])
    bars = []
    for f, rate in rates:
        bars.append(
            f'<div class="bar-row{" hardest" if rate < 0.5 else ""}">'
            f'<span>{html.escape(f)}</span>'
            f'<span class="bar-track"><span class="bar-fill" style="width:{rate * 100:.0f}%"></span></span>'
            f'<span class="num">{rate * 100:.1f}%</span></div>')
    return bars


def render_section(meta: dict, rows: list[dict]) -> str:
    game = meta["game"]
    fields, f1_fields = meta["fields"], meta["f1_fields"]
    model_rows = compute_model_rows(rows, fields, f1_fields)
    trs = render_model_rows(model_rows)
    bars = render_field_bars(rows, fields)
    n_models = len({r["model"] for r in rows})
    n_images = len({r["image"] for r in rows})
    f1_head = ('<th class="num">F1</th>' if f1_fields else "")
    return SECTION_TEMPLATE.format(
        gid=html.escape(game), title=game.title(), ver=short_version(meta["version"]),
        models=n_models, images=n_images, calls=len(rows), f1_head=f1_head,
        rows="\n".join(trs), bars="\n".join(bars),
        note=NOTES.get(game, DEFAULT_NOTE))


def render_dataset_links(sections: list[dict]) -> str:
    links = []
    for sec in sections:
        game = sec["meta"]["game"]
        ver = short_version(sec["meta"]["version"])
        url = f"https://huggingface.co/datasets/sightread-bench/{game}-v{ver}"
        links.append(f'<a href="{url}">{game.title()} dataset</a> &nbsp;·&nbsp;\n  ')
    return "".join(links)


def main() -> int:
    sections = discover_sections()
    if not sections:
        print("no game sections found under leaderboard/<game>/results.csv", file=sys.stderr)
        return 1
    parts = [
        f'<h2 id="top">Leaderboard</h2>\n<p class="tag">Games: '
        + " &nbsp;·&nbsp; ".join(
            f'<a href="#{html.escape(s["meta"]["game"])}">{s["meta"]["game"].title()}</a>'
            for s in sections)
        + "</p>"
    ]
    parts += [render_section(s["meta"], s["rows"]) for s in sections]
    html_out = (TEMPLATE
                .replace("__LINKS__", render_dataset_links(sections))
                .replace("__SECTIONS__", "\n\n".join(parts)))
    OUT.write_text(html_out, encoding="utf-8")
    n_calls = sum(len(s["rows"]) for s in sections)
    print(f"wrote {OUT} ({len(sections)} games, {n_calls} calls)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
