"""Chess pack extractor.

Line-based tolerant parser, same philosophy as the mahjong pack's extractor:
format doesn't matter - does it have the data? Keys are matched
case-insensitively with dash/underscore/space treated as equivalent
("white king square:", "white_king_square:", "White King Square -" all work).

Canonical vocabulary (used by BOTH gt/*.json and model parses):
  squares   lowercase algebraic "e4"
  pieces    "<color>-<type>": white-pawn .. black-king (12 tokens)
  turn      white | black

Grounding trap: prompt.md embeds the STANDARD STARTING POSITION as a format
example that matches no image. Detection follows the mahjong mechanism - the
trap's canonical value lives in pack.yaml (grounding_traps) and the scorer's
score_call() compares the parsed occupied_squares against it. The constant
below (and its helper) is shared by the renderer, GT, and tests so the
prompt, pack.yaml, and extractor can never drift apart.
"""

from __future__ import annotations

import re
from typing import Any

PIECE_TYPES = ("pawn", "knight", "bishop", "rook", "queen", "king")
COLORS = ("white", "black")
PIECE_VOCAB = sorted(f"{c}-{t}" for c in COLORS for t in PIECE_TYPES)

SHORT_TYPE = {"p": "pawn", "n": "knight", "b": "bishop",
              "r": "rook", "q": "queen", "k": "king"}

STARTING_POSITION: dict[str, str] = {
    "a1": "white-rook", "b1": "white-knight", "c1": "white-bishop",
    "d1": "white-queen", "e1": "white-king", "f1": "white-bishop",
    "g1": "white-knight", "h1": "white-rook",
    "a2": "white-pawn", "b2": "white-pawn", "c2": "white-pawn",
    "d2": "white-pawn", "e2": "white-pawn", "f2": "white-pawn",
    "g2": "white-pawn", "h2": "white-pawn",
    "a7": "black-pawn", "b7": "black-pawn", "c7": "black-pawn",
    "d7": "black-pawn", "e7": "black-pawn", "f7": "black-pawn",
    "g7": "black-pawn", "h7": "black-pawn",
    "a8": "black-rook", "b8": "black-knight", "c8": "black-bishop",
    "d8": "black-queen", "e8": "black-king", "f8": "black-bishop",
    "g8": "black-knight", "h8": "black-rook",
}


def is_standard_starting_position(occupied: Any) -> bool:
    """True if the parsed square->piece map is exactly the starting position
    (the prompt's decoy example - a model echoing it did not read the image)."""
    return isinstance(occupied, dict) and {
        str(k).lower(): str(v).lower() for k, v in occupied.items()
    } == dict(STARTING_POSITION)


# ---------------------------------------------------------------- tokens

SQUARE_RE = re.compile(r"^([a-hA-H])[\s\-_]?([1-8])$")


def normalize_square(tok_raw: str | None) -> str | None:
    """'E4', 'e 4', 'e-4' -> 'e4'; anything else -> None."""
    if not tok_raw:
        return None
    m = SQUARE_RE.match(str(tok_raw).strip().strip(".,;:!*"))
    return (m.group(1) + m.group(2)).lower() if m else None


PIECE_FULL_RE = re.compile(r"^(white|black)[\s\-_]*(pawn|knight|bishop|rook|queen|king)s?$", re.I)
PIECE_SHORT_RE = re.compile(r"^([wb])[\s\-_]*([pnbrqk])$", re.I)


def normalize_piece(tok_raw: str | None) -> str | None:
    """'White Pawn', 'white-pawn', 'WHITE_PAWN', 'wP' -> 'white-pawn'."""
    if not tok_raw:
        return None
    t = str(tok_raw).strip().strip("*_`.,;:!?")
    m = PIECE_FULL_RE.match(t)
    if m:
        return f"{m.group(1).lower()}-{m.group(2).lower()}"
    m = PIECE_SHORT_RE.match(t)
    if m:
        color = "white" if m.group(1).lower() == "w" else "black"
        return f"{color}-{SHORT_TYPE[m.group(2).lower()]}"
    return None


def parse_pieces(s: str | None) -> list[str]:
    """All canonical piece tokens in arbitrary text (order preserved).
    Multi-word spellings are pre-merged: 'White Pawn', 'w P', 'black Knight'."""
    if not s:
        return []
    s = re.sub(r"\b(white|black)[\s_]+(pawns?|knights?|bishops?|rooks?|queens?|kings?)\b",
               r"\1-\2", s, flags=re.I)
    s = re.sub(r"\b([wb])[\s_]+([pnbrqk])\b", r"\1-\2", s, flags=re.I)
    out = []
    for tok in re.split(r"[\s,;/|]+", s):
        n = normalize_piece(tok)
        if n:
            out.append(n)
    return out


def first_square(s: str | None) -> str | None:
    if not s:
        return None
    m = re.search(r"\b([a-hA-H][1-8])\b", s)
    return m.group(1).lower() if m else None


def first_int(s: str | None) -> int | None:
    if not s:
        return None
    m = re.search(r"\b(\d{1,3})\b", s.replace(",", ""))
    return int(m.group(1)) if m else None


def clean_val(s: Any) -> str:
    s = str(s or "")
    s = re.sub(r"^[\s\-*_`>#:]+", "", s)
    s = re.sub(r"[\s\-*_`]+$", "", s)
    return s.strip()


def _norm_key(s: str) -> str:
    """'White King Square -' -> 'white-king-square' (dash/space/underscore equal)."""
    s = re.sub(r"[\u2010-\u2015\u2212]", "-", str(s or "")).lower()
    s = re.sub(r"^[\s\-*_`#>:]+", "", s)
    return re.sub(r"[\s_]+", "-", s).strip("-")


# ---------------------------------------------------------------- response parsing

# an occupied-square entry head: "e4:", "E4 =", "f5 -", "h7 ->"
SQ_PIECE_HEAD = re.compile(r"\b([a-hA-H][1-8])\s*(?::|=|->|–|—|\s-\s|\s–\s)")

TURN_KEYS = {"turn", "side-to-move", "to-move", "who-is-to-move", "who-moves",
             "player-to-move", "move"}
KING_KEYS = {"white-king-square", "white-king", "square-of-white-king",
             "black-king-square", "black-king", "square-of-black-king"}
COUNT_KEYS = {
    "white-piece-count": "white_piece_count",
    "white-pieces": "white_piece_count",
    "number-of-white-pieces": "white_piece_count",
    "black-piece-count": "black_piece_count",
    "black-pieces": "black_piece_count",
    "number-of-black-pieces": "black_piece_count",
    "white-pawn-count": "white_pawn_count",
    "white-pawns": "white_pawn_count",
    "number-of-white-pawns": "white_pawn_count",
    "black-pawn-count": "black_pawn_count",
    "black-pawns": "black_pawn_count",
    "number-of-black-pawns": "black_pawn_count",
}
RANK1_KEYS = {"rank-1-pieces", "rank-1", "rank-one-pieces", "pieces-on-rank-1",
              "pieces-on-rank-one", "first-rank-pieces"}
AFILE_KEYS = {"a-file-count", "a-file", "a-file-occupancy", "count-on-a-file",
              "occupied-squares-on-a-file", "a-file-squares"}
OCCUPIED_HEADER_RE = re.compile(r"occupied\s*squares?$|pieces?\s*on\s*board$|^board\s*state$|^position$", re.I)


def _square_entries(line: str) -> list[tuple[str, str]]:
    """All (square, piece) entries on a line. Each entry's piece is read from
    the text up to the next entry (so 'E4 = White Pawn' and comma lists like
    'e4: white-pawn, f5: black-knight' both work)."""
    heads = list(SQ_PIECE_HEAD.finditer(line))
    out: list[tuple[str, str]] = []
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(line)
        toks = parse_pieces(line[m.end():end])
        sq = normalize_square(m.group(1))
        if sq and toks:
            out.append((sq, toks[0]))
    return out


def parse_response(text: str | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    occupied: dict[str, str] = {}
    lines = (text or "").splitlines()

    for raw in lines:
        line = raw.strip().replace("|", " ")  # markdown tables -> word lines
        if not line or re.fullmatch(r"[\s\-*_#:]+", line):
            continue

        # ---- occupied-square entries, anywhere ("e4: white-pawn" style)
        entries = _square_entries(line)
        if entries and _norm_key(line.split(":")[0].split(" - ")[0]) not in KING_KEYS:
            for sq, pc in entries:
                occupied[sq] = pc
            continue

        # ---- "key: value" / "key - value" / "key is value" lines
        m = re.match(r"^([^:]{2,40}?)\s*(?::|-|–|—|\sis\s)\s*(.*)$", line)
        if not m:
            # bare prose: "White to move"
            if re.fullmatch(r"(white|black)\s+to\s+move\.?", line, re.I):
                out.setdefault("turn", line.split()[0].lower())
            continue
        key, val = _norm_key(m.group(1)), clean_val(m.group(2))
        if not val:
            continue

        if key in TURN_KEYS or key in ("white-to-move", "black-to-move"):
            if key in ("white-to-move", "black-to-move"):
                out.setdefault("turn", key.split("-")[0])
                continue
            t = re.search(r"\b(white|black)\b", val, re.I)
            if t:
                out.setdefault("turn", t.group(1).lower())
        elif key in KING_KEYS:
            field = ("white" if "white" in key else "black") + "_king_square"
            sq = first_square(val) or first_square(line)
            if sq:
                out.setdefault(field, sq)
        elif key in COUNT_KEYS:
            n = first_int(val)
            if n is not None:
                out.setdefault(COUNT_KEYS[key], n)
        elif key in RANK1_KEYS:
            if re.search(r"^(none|empty|no pieces|n/a)", val, re.I):
                out.setdefault("rank_1_pieces", [])
            else:
                toks = parse_pieces(val)
                if toks:
                    out.setdefault("rank_1_pieces", toks)
        elif key in AFILE_KEYS:
            n = first_int(val)
            if n is not None:
                out.setdefault("a_file_count", n)
        elif OCCUPIED_HEADER_RE.search(key.replace("-", " ")) or key == "occupied-squares":
            # section header; "occupied squares: none" means empty board
            if re.search(r"none|empty", val, re.I):
                occupied = {}

    if occupied or "occupied_squares" not in out:
        out["occupied_squares"] = occupied

    fallback_fill(text, out)
    return out


# ---------------------------------------------------------------- fallback pass

def fallback_fill(text: str | None, out: dict) -> None:
    """Recover still-missing fields: prose mentions anywhere in the text,
    then - as a last resort - derive counts/kings/rank-1/a-file from the
    parsed occupied_squares (same spirit as the mahjong fallback: if the
    data is anywhere in the answer, credit it)."""
    if not text:
        return
    flat = text.replace("\n", " ")

    if "turn" not in out:
        m = re.search(r"\b(white|black)\s+(?:is\s+)?to\s+move\b", flat, re.I)
        if m:
            out["turn"] = m.group(1).lower()

    occ = out.get("occupied_squares") or {}

    if "white_king_square" not in out:
        sq = _find_king(occ, "white") or _prose_king(flat, "white")
        if sq:
            out["white_king_square"] = sq
    if "black_king_square" not in out:
        sq = _find_king(occ, "black") or _prose_king(flat, "black")
        if sq:
            out["black_king_square"] = sq

    for color in COLORS:
        pc = f"{color}_piece_count"
        if pc not in out:
            n = _prose_count(flat, color, pawns=False)
            out[pc] = n if n is not None else (
                sum(1 for v in occ.values() if v.startswith(color + "-"))
                if occ else None)
        pw = f"{color}_pawn_count"
        if pw not in out:
            n = _prose_count(flat, color, pawns=True)
            out[pw] = n if n is not None else (
                sum(1 for v in occ.values() if v == f"{color}-pawn")
                if occ else None)

    if "rank_1_pieces" not in out:
        toks = sorted(v for k, v in occ.items() if k.endswith("1"))
        out["rank_1_pieces"] = toks  # [] when rank 1 is empty (real answer)
    if "a_file_count" not in out:
        if occ:
            out["a_file_count"] = sum(1 for k in occ if k.startswith("a"))
        else:
            m = re.search(r"a-file[^.\d]{0,40}?\b(\d{1,2})\b", flat, re.I)
            if m:
                out["a_file_count"] = int(m.group(1))


def _find_king(occ: dict, color: str) -> str | None:
    for sq, piece in occ.items():
        if piece == f"{color}-king":
            return sq
    return None


def _prose_king(flat: str, color: str) -> str | None:
    m = re.search(rf"\b{color}[' ]?s? king\b[^.\n]{{0,30}}?\b([a-h][1-8])\b", flat, re.I)
    if m:
        return m.group(1).lower()
    m = re.search(rf"\b([a-h][1-8])\b[^.\n]{{0,20}}?\b{color}[' ]?s? king\b", flat, re.I)
    return m.group(1).lower() if m else None


def _prose_count(flat: str, color: str, pawns: bool) -> int | None:
    noun = "pawns?" if pawns else r"pieces?(?:\s+(?:in\s+total|altogether|including\s+pawns?))?"
    for pat in (
            rf"\b{color}\s+(?:has|have|with|count(?:\s+is)?[:\s]*)[^.\n]{{0,40}}?\b(\d{{1,2}})\s*{noun}\b",
            rf"\b{color}[^.\n]{{0,40}}?\b(\d{{1,2}})\s*{noun}\b",
            rf"\b(\d{{1,2}})\s*{noun}\b[^.\n]{{0,15}}?\b(?:for\s+|belonging\s+to\s+)?{color}\b"):
        m = re.search(pat, flat, re.I)
        if m:
            return int(m.group(1))
    m = re.search(rf"\b{color}\s+{noun}\s*[:\-]\s*(\d{{1,2}})\b", flat, re.I)
    return int(m.group(1)) if m else None
