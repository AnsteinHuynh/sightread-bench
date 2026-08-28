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
- mahjong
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

# SightRead — Mahjong pack v0.1 (ground truth + prompt)

Hand-verified ground truth for the **SightRead** benchmark: exact game-state
extraction from screenshots by vision-language models.

**Not whether a model can play mahjong — whether it can see the board.**

- Repository: https://github.com/AnsteinHuynh/sightread-bench
- Package: `pip install sightread-bench`

## What's in here

| File | Purpose |
|---|---|
| `pack.yaml` | field spec: 22 fields with comparator types + grounding traps |
| `prompt.md` | the extraction prompt shown to every model |
| `gt/*.json` | 6 hand-verified full game states (sym-1..3, ind-1..3) |

Each GT state contains: 4 seat winds + 4 seat point counts, dora indicator
and computed dora value, round wind/number, wall tile count, room text, the
complete 14-tile hand (canonical multiset), three ordered discard rivers, and
four pon/chii/kan call states.

## What's deliberately NOT here

**The screenshots.** Game captures are copyrighted by their platforms
(MahjongSoul), so this repo ships ground truth + prompt only. To run the
benchmark, capture your own screenshots of the corresponding states and drop
them in `packs/mahjong/images/` (gitignored by design) — the GT filenames
name which state each image must show.

## Grounding trap

`prompt.md` contains an example hand that matches NO state
(`1m 2m 3m 1p 2p 3p 1s 2s 3s N S W N R`). A model whose extracted hand equals
it echoed the prompt instead of reading the image — SightRead's
**grounding-fidelity** signal, declared in `pack.yaml` and flagged
automatically by the scorer.

## Scoring

Format-agnostic: responses are parsed line-wise with a fallback pass that
recovers fields anywhere in the text. Hands score as unordered multisets
(exact + per-tile F1); discard rivers as ordered sequences; numbers exact;
text dash/case/quote-insensitive. Full logic in
`src/sightread/` at the repository above.

## Citation

```bibtex
@software{sightread2026,
  title  = {SightRead: Exact Game-State Extraction Benchmark for Vision-Language Models},
  author = {AnsteinHuynh},
  year   = {2026},
  url    = {https://github.com/AnsteinHuynh/sightread-bench}
}
```
