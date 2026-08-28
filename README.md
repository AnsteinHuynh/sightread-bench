<p align="center"><img src="assets/logo-B-1024.png" width="130" alt="SightRead logo"></p>

# SightRead

> **Can your vision-language model read the board at first sight?**

[![HuggingFace Space](https://img.shields.io/badge/%F0%9F%A4%97%20Space-Leaderboard-blue)](https://huggingface.co/spaces/sightread-bench/leaderboard)
[![HuggingFace dataset](https://img.shields.io/badge/%F0%9F%A4%97%20Dataset-mahjong--v0.1-yellow)](https://huggingface.co/datasets/sightread-bench/mahjong-v0.1)
![PyPI](https://img.shields.io/pypi/v/sightread-bench)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

SightRead is a benchmark for **exact game-state extraction from screenshots**.
Not whether a model can *play* chess or mahjong — whether it can *see the
board*: every seat, every tile, every piece, every number, exactly.

Existing game benchmarks (GameWorld, LMGame-Bench, MET-Bench) score agents
**playing** games, confounding perception with policy. SightRead removes
policy entirely and audits **perception**: field-by-field, run-by-run,
dollar-by-dollar.

---

## Why this matters

In the original mahjong benchmark run that seeded this project
(5 models × 6 screenshots × 3 runs, 22 fields, hand-verified ground truth):

| Model | Field accuracy | Hand-tile F1 | $/call |
|---|---|---|---|
| qwen3.8-27b (API) | **89.4% ± 7.3%** | 90.3% | $0.035 |
| qwen3.8-27b (local Q5_K_M, free) | 84.8% ± 9.6% | **95.2%** | **free** |
| glm-5.3-flash (API) | 74.7% ± 13.8% | 85.1% | $0.008 |

The headline findings are more interesting than the leaderboard:

- **Exact hands are the hardest field by 2×** (25.7% exact) — but per-tile F1
  shows models are *close*; all-or-nothing scoring hides it.
- **Seat winds flip between runs while seat points score 100%** — a clean
  dissociation between reading numbers (OCR) and spatial relational reasoning
  (which badge belongs to which seat). This is SightRead's central question.
- **Populated discard piles: ~19% correct for every model.** Unsolved.
- **A decoy example in the prompt catches models that echo the prompt instead
  of looking at the image** — now a first-class metric: *grounding fidelity*.
- A **free local model** beats every paid API on the hardest component metric.

## What SightRead measures

| Metric | What it tells you |
|---|---|
| **Field accuracy** (mean ± sd over k runs) | exact-match rate per state field |
| **Component F1** | closeness on multisets (hands, piece lists) — not all-or-nothing |
| **Grounding fidelity** | decoy-echo rate: did the model read the image or the prompt? |
| **Flip rate** | which fields *change between identical runs* — instability, per field |
| **Cost & latency** | $/call and accuracy-per-dollar, cached-token aware, local = $0 |

## Architecture

A **core** (game-agnostic) + **packs** (per-game contributions):

```
sightread-bench/
├── src/sightread/        # core: comparators, scorer, runner, cost, reports
├── packs/
│   ├── mahjong/          # complete: parser ported from the original benchmark
│   │   ├── pack.yaml     #    field spec + grounding traps
│   │   ├── extract.py    #    format-agnostic response parser
│   │   ├── prompt.md     #    the extraction prompt
│   │   ├── gt/           #    hand-verified ground truth (JSON)
│   │   └── images/       #    screenshots stay LOCAL (gitignored - copyrighted)
│   └── chess/            # scaffold: FEN-driven GT generation, contamination notes
├── models.example.yaml   # OpenAI-compatible endpoints; llama-server works as-is
├── install.bat / .sh     # one-command setup: creates venv/, installs, verifies
└── results/              # calls.jsonl -> results.csv + leaderboard.md
```

**Adding a game = adding a directory.** See [docs/adding-a-game.md](docs/adding-a-game.md).
Scoring runs identically across games; the leaderboard is generated, not hand-edited.

## Requirements

- **Python 3.11+** — the only real prerequisite. Get it at
  [python.org/downloads](https://www.python.org/downloads/); on Windows, tick
  **"Add python.exe to PATH"** during setup. You never have to write Python code.
- **Git** — to clone this repo (or download the ZIP from the green **Code**
  button and unzip it).
- Nothing else: no GPU, no database, no account. Everything runs on your machine.

## Installation

### Automatic (recommended)

1. Get the repo and go into it:
   ```bash
   git clone https://github.com/AnsteinHuynh/sightread-bench
   cd sightread-bench
   ```
2. Run the installer:
   - **Windows:** double-click `install.bat`
   - **macOS / Linux:** `./install.sh`

That's it. The installer creates an isolated Python environment in `venv/`
**inside this folder** — nothing else on your system is installed or changed —
installs the `sightread` command into it, and verifies by printing the version.
Takes about a minute.

### Manual (if you'd rather see exactly what happens)

Open a terminal **inside the cloned `sightread-bench` folder** — on Windows:
right-click the folder → *Open in Terminal*. The prompt should end with
`sightread-bench>`.

```bash
# create an isolated environment in this folder
python -m venv venv

# activate it (do this every time you open a new terminal)
venv\Scripts\activate           # Windows
source venv/bin/activate        # macOS / Linux

# install: reads pyproject.toml in this folder and puts the `sightread`
# command into the venv (downloads pyyaml + httpx only)
pip install -e .

# verify
sightread --version
```

Your prompt now starts with `(venv)` — commands use the isolated environment,
not your system Python.

## Updating

- **Windows:** double-click `update.bat`
- **macOS / Linux:** `./update.sh`

The updater pulls the latest code and refreshes the venv. Manual equivalent:

```bash
cd sightread-bench
git pull                        # get the latest code
venv\Scripts\activate           # Windows  (macOS/Linux: source venv/bin/activate)
pip install -e .                # refresh dependencies
```

## Your first command

With the venv active:

```bash
sightread check --pack packs/mahjong
```

Expected output:

```
pack 'mahjong' v0.1.0: 22 fields, 6 GT states, 6 images
  all checks passed
```

`check` validates one **pack** — a game as a directory: `pack.yaml` (the 22
fields to extract), `prompt.md` (what models receive), `extract.py` (parses
model replies), `gt/` (hand-verified answer keys), `images/` (screenshots).
Free, local, sends nothing anywhere.

> [!NOTE]
> **On a fresh clone** you will additionally see `! images/: no screenshots
> found`. That is expected: game screenshots are copyrighted, so they are never
> committed. Packs ship prompts + answer keys; drop screenshots into
> `packs/mahjong/images/` yourself (named to match `gt/*.json`). See
> `packs/mahjong/DATASET_CARD.md`. Every other check should pass.

## Running a benchmark (check → run → score)

```bash
# 1. validate a pack (free, local)
sightread check --pack packs/mahjong

# 2. run models — THE ONLY STEP THAT COSTS MONEY (paid APIs; local = $0)
cp models.example.yaml models.yaml   # list models; API keys via env vars
sightread run --pack packs/mahjong --models models.yaml --runs 3 --out results

# 3. score + leaderboard (free, local)
sightread score --pack packs/mahjong --calls results/calls.jsonl --out results
```

- **run** sends each screenshot + the pack's prompt to every model in
  `models.yaml`, `--runs` times each, appending raw replies to
  `results/calls.jsonl`. Resume-safe: interrupt it and re-run the same command
  to continue where it stopped. Ballpark cost for mahjong: 6 screenshots ×
  3 runs = 18 calls/model ≈ **$0.63/model** at $0.035/call (the priciest model
  in the example file) — check your provider's pricing for real numbers.
- **score** grades the call log against `gt/` and writes `results/results.csv`
  + a human-readable `results/leaderboard.md` (like the published one).
- **Local models:** `llama-server --port 5006`, then point `base_url` at
  `http://127.0.0.1:5006/v1` in `models.yaml` — same OpenAI-compatible path,
  $0/call.

Next steps: [adding a model](docs/adding-a-model.md) ·
[adding a game](docs/adding-a-game.md)

## FAQ

**Do I need to know Python?** No. You need Python *installed*, but you never
write or read Python to use SightRead.

**Where does `pip install -e .` install to?** The `.` means "this folder": pip
reads `pyproject.toml` from the folder you are in and installs the `sightread`
command into the **active environment** (the venv) — not into the folder. The
`-e` ("editable") means that command runs this folder's code directly, so edits
to `src/` take effect immediately, no reinstall.

**Which Python gets used?** The one in `venv/`. Your system Python is untouched.

**Where do results go?** `results/` in the repo folder. Raw call logs never
leave your machine (`results/` is gitignored); only aggregates are meant for
publishing.

**Do I need API keys?** Only for `sightread run` with cloud models — `check`
and `score` work without anything.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `'sightread' is not recognized` (Windows) | The venv isn't active in this terminal. Run `venv\Scripts\activate` first, or call `venv\Scripts\sightread.exe` by full path. |
| `python` opens the Microsoft Store / not found | Python isn't installed or not on PATH. Reinstall from python.org, ticking **Add python.exe to PATH**. |
| `FileNotFoundError: ...packs\mahjong\pack.yaml not found` | You're in the wrong folder. `cd` into `sightread-bench` first — `--pack` paths are relative to where you run the command. |
| pip errors about the Python version | SightRead needs Python **3.11+**. Check with `python --version`. |
| `check` says images missing | Expected on a fresh clone — screenshots are never distributed. See the note above. |

## Packs

| Pack | Status | Ground truth | Visual difficulty |
|---|---|---|---|
| mahjong (riichi/MahjongSoul) | **ready** | hand-verified, 22 fields | tiny tiles, spatial seat rotation |
| chess | scaffold | programmatic (FEN) | requires non-standard skins: models memorize standard diagrams |
| card games | planned | programmatic (deck state) | occlusion, deduced hidden state |
| go | planned | programmatic (SGF) | counting; near-empty boards need careful design |

## Roadmap

- [ ] port remaining parser unit tests from the original harness (68 total)
- [ ] chess pack: contamination-resistant renderer (random piece sets/skins)
- [ ] held-out private packs per game (submission-time evaluation)
- [ ] HuggingFace dataset + leaderboard Space
- [ ] prompt-scaffolding ablation: does describing the seat layout fix wind flips?

## Citation

```bibtex
@software{sightread2026,
  title  = {SightRead: Exact Game-State Extraction Benchmark for Vision-Language Models},
  author = {ansteinhuynh},
  year   = {2026},
  url    = {https://github.com/ansteinhuynh/sightread-bench}
}
```

## License

MIT. Screenshots from game platforms are **not** included in this repository —
packs ship ground truth + prompts; capture images locally per the pack README.
