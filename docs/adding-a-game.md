# Adding a game to SightRead

A game is a **pack**: one directory, zero core changes.

```
packs/mygame/
├── pack.yaml      # metadata + field spec + grounding traps
├── prompt.md      # the extraction prompt shown to models
├── extract.py     # parse_response(text) -> dict  (canonical vocabulary)
├── gt/            # one JSON per image, same canonical vocabulary
└── images/        # screenshots (local-only, gitignored)
```

## 1. Define the field spec (`pack.yaml`)

Each field has a comparator type (see `src/sightread/fields.py`):

- `text` - strings, normalized (case/quotes/dashes): room names, FEN castling
- `number` - scores, counts, move numbers
- `enum` - closed sets: winds, side-to-move
- `multiset` - unordered collections: tile hands, piece lists (set `f1: true`
  to get component-F1)
- `sequence` - ordered lists: discard rivers, move sequences
- `mapping` - dicts: chess square -> piece
- `structure` - nested JSON: pon/chii call states

## 2. Write the parser (`extract.py`)

One contract: `parse_response(text: str) -> dict[str, field]`, emitting the
SAME canonical vocabulary your GT uses. Philosophy from the original
benchmark: **format does not matter - does it have the data?** Parse
generously (any line that carries the data counts), then add a fallback pass
that recovers still-missing fields from anywhere in the text.

Look at `packs/mahjong/extract.py` for the full pattern: line pass ->
section detection -> fallback fill.

## 3. Ground truth (`gt/*.json`)

One JSON per screenshot with every field non-null. `sightread check --pack
packs/mygame` enforces completeness, enum membership, and image matching.

## 4. Add grounding traps (recommended)

Embed an example in the prompt whose values match NO screenshot, then declare
it in `grounding_traps`. Models that echo it get flagged: `copied_example_hand`,
`echoed_starting_position`... This is SightRead's signature metric.

## 5. Ship it

- `sightread check` green (locally, with images present)
- unit tests for your parser in `tests/`
- PR: the leaderboard picks your pack up automatically
