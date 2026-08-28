---
license: mit
task_categories:
- visual-question-answering
- image-text-to-text
language:
- en
tags:
- benchmark
- games
- chess
- vision-language-models
- state-extraction
- computer-vision
- evaluation
size_categories:
- n<1K
configs:
- config_name: default
  data_files:
  - split: gt
    path: gt/*.json
---

# SightRead — Chess pack v0.2 (ground truth + prompt)

Procedurally generated chess positions for the **SightRead** benchmark: exact
position extraction from rendered board images by vision-language models.

**Not whether a model can play chess — whether it can see the board.**

- Repository: https://github.com/AnsteinHuynh/sightread-bench
- Package: `pip install sightread-bench`

## What's in here

| File | Purpose |
|---|---|
| `pack.yaml` | field spec: 10 fields with comparator types + grounding trap |
| `prompt.md` | the extraction prompt shown to every model |
| `gt/*.json` | 6 playout positions (3 busy 20-28 pieces, 3 sparse 8-14) |

Each GT state contains: side to move, the full square→piece map, both king
squares, per-side piece and pawn counts, the rank-1 piece multiset, and the
a-file occupancy count, plus passthrough provenance keys (`fen`, `seed`,
`image`, `generator`).

## Reachable and contamination-resistant by construction

Positions are sampled from **seeded random chess playouts** that start from
the standard starting position and play legal moves (captures preferred)
until the piece count enters the target band. Every position therefore:

- **arose from a real legal game** — pawn structures, castling rights and
  promotions are all genuine; no "technically legal but impossible-looking"
  boards (e.g. same-color double bishops can only appear if a promotion in
  the actual playout produced them);
- **matches no position in FEN databases or training corpora** (seeded
  random play, not openings theory).

Images are re-generable byte-identically (same python-chess major version —
the `render` extra pins it):

```
python tools/render_chess.py --out packs/chess --count 6 --seed 20260828
```

Rendering is PIL-only (Unicode piece glyphs from Segoe UI Symbol), so the
pack has no cairo/svg dependencies. Images live in `packs/chess/images/`
(gitignored by design — they are re-renderable from the committed seeds).

Provenance: v0.1 placed random piece sets on an empty board with static
legality checks; a reviewer caught a same-color double-bishop position
there — legal only via promotion, but impossible-looking — and v0.2 replaced
that generator with playout sampling.

## Grounding trap

`prompt.md` embeds a full extracted answer for the **standard starting
position** as a format example, which matches NO image (generated positions
have 8-28 pieces). A model whose extracted board equals it echoed its
memorized starting position instead of reading the image — SightRead's
**grounding-fidelity** signal, declared in `pack.yaml` and flagged
automatically by the scorer.

## Scoring

Format-agnostic: responses are parsed line-wise (keys matched
case/dash/space-insensitively) with a fallback pass that derives counts,
king squares, rank-1 pieces and a-file occupancy from the parsed board map
when possible. Boards score as exact mappings; rank-1 pieces as multisets;
numbers exact; squares case-insensitive text. Full logic in `src/sightread/`
at the repository above.

## Citation

```bibtex
@software{sightread2026,
  title  = {SightRead: Exact Game-State Extraction Benchmark for Vision-Language Models},
  author = {AnsteinHuynh},
  year   = {2026},
  url    = {https://github.com/AnsteinHuynh/sightread-bench}
}
```
