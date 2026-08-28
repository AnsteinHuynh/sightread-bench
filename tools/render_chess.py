"""Deterministic chess board renderer + ground-truth generator for the
SightRead chess pack (PIL only - no cairo/svg dependencies).

v0.2: positions are sampled from SEEDED RANDOM CHESS PLAYOUTS. Each candidate
plays legal moves (captures preferred) from the standard starting position
with python-chess, and the walk stops once the piece count falls inside the
target band. Every emitted position is therefore REACHABLE BY CONSTRUCTION:
genuine pawn structures, genuine castling rights, no same-color bishop pairs
unless a promotion actually produced them. (v0.1 placed random piece sets on
an empty board with static-legality checks; a reviewer caught a technically-
legal but impossible-looking same-color double-bishop position there, which
is exactly the credibility hole playouts close.)

Usage:
  python tools/render_chess.py --out packs/chess --count 6 --seed 20260828

Moves and stop decisions all come from the seeded RNG, so every image is
reproducible byte-for-byte with the same python-chess major version (the
render extra pins it). Positions must additionally pass board.is_valid()
and be non-terminal (not mate/stalemate/draw-claimed). Pack distribution:
half "busy" positions (20-28 pieces), half "sparse" (8-14 pieces).
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import chess
from PIL import Image, ImageDraw, ImageFont

GENERATOR = "tools/render_chess.py v0.2 (playout)"

# ---------------------------------------------------------------- rendering consts
SQ = 105                                # square size in px
BOARD = SQ * 8                          # 840
PAD = 30                                # side padding (rank-number column)
TOP = 60                                # turn-indicator bar
BOTTOM = 60                             # file-letter strip
WIDTH, HEIGHT = BOARD + 2 * PAD, TOP + BOARD + BOTTOM   # 900 x 960
LIGHT, DARK = "#f0d9b5", "#b58863"
BORDER = "#6b5a48"
BAR_BG, LABEL_GRAY, TEXT_GRAY = "#f2f0ec", "#8a8a8a", "#333333"

# Font candidates, first existing path wins. Windows Segoe fonts keep local
# renders byte-identical to the originals; DejaVu (present on Linux CI and
# most distros) covers the chess glyphs there; PIL's scalable default is the
# last resort so rendering never hard-fails on an exotic system.
_SYMBOL_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\seguisym.ttf",                               # Windows
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",              # Debian/Ubuntu
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",                       # Fedora
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",         # macOS
)
_TEXT_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\segoeui.ttf",                                # Windows
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",              # Debian/Ubuntu
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",                       # Fedora
    "/System/Library/Fonts/Helvetica.ttc",                          # macOS
)


def _first_existing(candidates: tuple[str, ...]) -> str | None:
    for p in candidates:
        if Path(p).is_file():
            return p
    return None


_SYMBOL_FONT = _first_existing(_SYMBOL_FONT_CANDIDATES)
_TEXT_FONT = _first_existing(_TEXT_FONT_CANDIDATES)


def _font(path: str | None, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if path is not None:
        return ImageFont.truetype(path, size)
    try:
        return ImageFont.load_default(size=size)    # Pillow >= 10.1, scalable
    except TypeError:
        return ImageFont.load_default()

GLYPH = {"king": "\u265A", "queen": "\u265B", "rook": "\u265C",
         "bishop": "\u265D", "knight": "\u265E", "pawn": "\u265F"}
GLYPH.update({chess.KING: GLYPH["king"], chess.QUEEN: GLYPH["queen"],
              chess.ROOK: GLYPH["rook"], chess.BISHOP: GLYPH["bishop"],
              chess.KNIGHT: GLYPH["knight"], chess.PAWN: GLYPH["pawn"]})
TOKEN = {  # python-chess Piece -> canonical pack token
    (chess.PAWN, chess.WHITE): "white-pawn", (chess.PAWN, chess.BLACK): "black-pawn",
    (chess.KNIGHT, chess.WHITE): "white-knight", (chess.KNIGHT, chess.BLACK): "black-knight",
    (chess.BISHOP, chess.WHITE): "white-bishop", (chess.BISHOP, chess.BLACK): "black-bishop",
    (chess.ROOK, chess.WHITE): "white-rook", (chess.ROOK, chess.BLACK): "black-rook",
    (chess.QUEEN, chess.WHITE): "white-queen", (chess.QUEEN, chess.BLACK): "black-queen",
    (chess.KING, chess.WHITE): "white-king", (chess.KING, chess.BLACK): "black-king",
}

RETRY_LIMIT = 500
CAPTURE_BIAS = 0.75     # probability of taking a capture when one exists
BAND_STOP_PROB = 0.35   # per-ply chance of stopping once inside the band
MAX_PLIES = 600


# ---------------------------------------------------------------- position generation

def playout_position(seed: str | int, total_range: tuple[int, int]) -> chess.Board:
    """Play a seeded random game from the standard starting position and
    return a non-terminal mid-game position whose total piece count falls
    in total_range.

    Reachable by construction: every position arises from legal play, so
    pawn structures, castling rights and promotions are all genuine. Piece
    count decreases by at most one per ply, so the walk always enters the
    band from above; a stop is accepted only when the board is fully valid.
    """
    rng = random.Random(str(seed))
    lo, hi = total_range
    for _ in range(RETRY_LIMIT):
        board = chess.Board()           # standard starting position
        while board.ply() <= MAX_PLIES:
            moves = list(board.legal_moves)
            if not moves:
                break                   # terminal position - fresh game
            captures = [m for m in moves if board.is_capture(m)]
            move = (rng.choice(captures) if captures and rng.random() < CAPTURE_BIAS
                    else rng.choice(moves))
            board.push(move)
            n = len(board.piece_map())
            if lo <= n <= hi and rng.random() < BAND_STOP_PROB:
                if board.is_valid() and not board.is_game_over():
                    return board
                break                   # degenerate stop (rare) - fresh game
            if n < lo:
                break                   # walked through the band - fresh game
    raise RuntimeError(
        f"no playout position in {total_range} after {RETRY_LIMIT} games (seed={seed})")


# ---------------------------------------------------------------- ground truth

def build_gt(board: chess.Board, turn: str, seed, image_name: str) -> dict:
    occupied = {chess.square_name(sq): TOKEN[(piece.piece_type, piece.color)]
                for sq, piece in board.piece_map().items()}
    return {
        "turn": turn,
        "occupied_squares": dict(sorted(occupied.items())),
        "white_king_square": chess.square_name(board.king(chess.WHITE)),
        "black_king_square": chess.square_name(board.king(chess.BLACK)),
        "white_piece_count": sum(1 for p in occupied.values() if p.startswith("white-")),
        "black_piece_count": sum(1 for p in occupied.values() if p.startswith("black-")),
        "white_pawn_count": sum(1 for p in occupied.values() if p == "white-pawn"),
        "black_pawn_count": sum(1 for p in occupied.values() if p == "black-pawn"),
        "rank_1_pieces": sorted(p for sq, p in occupied.items() if sq.endswith("1")),
        "a_file_count": sum(1 for sq in occupied if sq.startswith("a")),
        # passthrough keys (not scored; provenance + reproduction)
        "fen": board.fen(),
        "seed": seed,
        "image": image_name,
        "generator": GENERATOR,
    }


# ---------------------------------------------------------------- rendering

def render_board(board: chess.Board, turn: str) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BAR_BG)
    d = ImageDraw.Draw(img)
    piece_font = _font(_SYMBOL_FONT, int(SQ * 0.72))
    label_font = _font(_TEXT_FONT, 24)
    bar_font = _font(_TEXT_FONT, 30)

    # turn indicator bar
    d.rectangle([0, 0, WIDTH, TOP], fill=BAR_BG)
    d.text((WIDTH // 2, TOP // 2), f"{turn.capitalize()} to move",
           font=bar_font, fill=TEXT_GRAY, anchor="mm")

    x0, y0 = PAD, TOP
    for r in range(8):          # r=0 -> rank 8 (top)
        for f in range(8):      # f=0 -> file a
            x, y = x0 + f * SQ, y0 + r * SQ
            d.rectangle([x, y, x + SQ, y + SQ],
                        fill=LIGHT if (f + r) % 2 == 0 else DARK)
            sq = chess.square(f, 7 - r)
            piece = board.piece_at(sq)
            if piece:
                color = piece.color
                d.text((x + SQ // 2, y + SQ // 2 + SQ // 16), GLYPH[piece.piece_type],
                       font=piece_font, anchor="mm",
                       fill="#ffffff" if color else "#1a1d29",
                       stroke_width=2,
                       stroke_fill="#3d3d3d" if color else "#cfcfcf")

    # thin border around the board
    d.rectangle([x0, y0, x0 + BOARD - 1, y0 + BOARD - 1], outline=BORDER, width=2)

    # labels: files a-h (bottom), ranks 8-1 (left)
    for f in range(8):
        d.text((x0 + f * SQ + SQ // 2, y0 + BOARD + BOTTOM // 2),
               "abcdefgh"[f], font=label_font, fill=LABEL_GRAY, anchor="mm")
    for r in range(8):
        d.text((PAD // 2, y0 + r * SQ + SQ // 2),
               str(8 - r), font=label_font, fill=LABEL_GRAY, anchor="mm")
    return img


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="packs/chess", help="pack directory")
    ap.add_argument("--count", type=int, default=6, help="number of positions")
    ap.add_argument("--seed", type=int, default=20260828, help="base RNG seed")
    args = ap.parse_args(argv)

    pack = Path(args.out)
    img_dir, gt_dir = pack / "images", pack / "gt"
    img_dir.mkdir(parents=True, exist_ok=True)
    gt_dir.mkdir(parents=True, exist_ok=True)

    busy_n = (args.count + 1) // 2          # ~20-28 pieces
    for i in range(1, args.count + 1):
        rng_seed = f"{args.seed}:{i}"
        total_range = (20, 28) if i <= busy_n else (8, 14)
        board = playout_position(rng_seed, total_range)
        turn = "white" if board.turn == chess.WHITE else "black"
        stem = f"chess-{args.seed}{i}"
        img = render_board(board, turn)
        img.save(img_dir / f"{stem}.png")
        gt = build_gt(board, turn, rng_seed, f"{stem}.png")
        (gt_dir / f"{stem}.json").write_text(
            json.dumps(gt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  {stem}: {len(gt['occupied_squares'])} pieces, turn {turn}")
    print(f"wrote {args.count} images + GT files to {pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
