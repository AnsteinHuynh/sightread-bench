"""Deterministic chess board renderer + ground-truth generator for the
SightRead chess pack (PIL only - no cairo/svg dependencies).

Generates RANDOM legal-ish positions from a seeded RNG (seed stored in each
GT json, so every image is reproducible byte-for-byte), renders them as PNG
boards, and emits gt/*.json with all 10 pack fields plus passthrough keys
(fen, seed, image, generator).

Usage:
  python tools/render_chess.py --out packs/chess --count 6 --seed 20260901

Legality rules enforced (see report): both kings present and not adjacent,
no pawns on ranks 1/8, at most 8 pawns per side, total pieces 8..28, side
NOT to move is not in check. Each candidate position is additionally
validated with python-chess board.status(); positions failing full FIDE
validation (rare: e.g. bishops-on-one-color style exotic checks) are retried,
and after RETRY_LIMIT attempts the minimum rule set above is accepted.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import chess
from PIL import Image, ImageDraw, ImageFont

GENERATOR = "tools/render_chess.py v0.1"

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


# ---------------------------------------------------------------- position generation

def _piece_set(rng: random.Random, color: chess.Color) -> list[chess.PieceType]:
    """Realistic random piece set for one side (no promotion exotics)."""
    pieces = [chess.KING]
    pieces += [chess.PAWN] * rng.randint(0, 8)
    for pt, cap in ((chess.KNIGHT, 2), (chess.BISHOP, 2),
                    (chess.ROOK, 2), (chess.QUEEN, 1)):
        pieces += [pt] * rng.randint(0, cap)
    return pieces


def generate_position(seed: str | int, total_range: tuple[int, int]
                      ) -> tuple[chess.Board, str, bool]:
    """Seeded random position.

    Returns (board, turn, fully_validated). Enforced minimum rules: both
    kings, kings not adjacent, no pawns on ranks 1/8, <=8 pawns/side,
    side-not-to-move not in check. Attempts full board.status() validation
    first and only relaxes to the minimum rules after RETRY_LIMIT tries.
    """
    rng = random.Random(str(seed))
    lo, hi = total_range
    for _ in range(RETRY_LIMIT):
        white, black = _piece_set(rng, chess.WHITE), _piece_set(rng, chess.BLACK)
        if lo <= len(white) + len(black) <= hi:
            break
    else:  # piece-count retry failed (cannot happen for 8..28) - clamp pawns
        white = white[: max(1, lo // 2)]
        black = black[: max(1, lo - len(white))]

    for attempt in range(RETRY_LIMIT):
        board = chess.Board(None)  # empty board, no castling/ep rights
        squares = list(chess.SQUARES)
        rng.shuffle(squares)
        cursor = 0

        # pawns first, restricted to ranks 2-7
        pawn_squares = [s for s in squares if 2 <= chess.square_rank(s) + 1 <= 7]
        rng.shuffle(pawn_squares)
        used: set[int] = set()
        for pieces in (white, black):
            color = chess.WHITE if pieces is white else chess.BLACK
            for pt in pieces:
                if pt == chess.PAWN and pawn_squares:
                    sq = pawn_squares.pop()
                    board.set_piece_at(sq, chess.Piece(pt, color))
                    used.add(sq)
        for pieces in (white, black):
            color = chess.WHITE if pieces is white else chess.BLACK
            for pt in pieces:
                if pt == chess.PAWN:
                    continue
                while cursor < 64 and squares[cursor] in used:
                    cursor += 1
                board.set_piece_at(squares[cursor], chess.Piece(pt, color))
                used.add(squares[cursor])
                cursor += 1

        wk, bk = board.king(chess.WHITE), board.king(chess.BLACK)
        if wk is None or bk is None:
            continue
        if max(abs(chess.square_file(wk) - chess.square_file(bk)),
               abs(chess.square_rank(wk) - chess.square_rank(bk))) <= 1:
            continue  # adjacent kings - retry

        turn = chess.WHITE if rng.random() < 0.5 else chess.BLACK
        board.turn = turn
        # side NOT to move must not be in check (illegal "captured king" state)
        opp_king = board.king(not turn)
        if opp_king is not None and board.is_attacked_by(turn, opp_king):
            continue

        status = board.status()
        if status == chess.STATUS_VALID:
            return board, ("white" if turn == chess.WHITE else "black"), True
        if attempt >= RETRY_LIMIT - 1:
            # minimum rules are all satisfied; accept the exotic position
            return board, ("white" if turn == chess.WHITE else "black"), False
    raise RuntimeError("unreachable")


# ---------------------------------------------------------------- ground truth

def build_gt(board: chess.Board, turn: str, seed, image_name: str,
             fully_validated: bool = True) -> dict:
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
        "generator": GENERATOR + ("" if fully_validated else " (relaxed-validation)"),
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
    ap.add_argument("--seed", type=int, default=20260901, help="base RNG seed")
    args = ap.parse_args(argv)

    pack = Path(args.out)
    img_dir, gt_dir = pack / "images", pack / "gt"
    img_dir.mkdir(parents=True, exist_ok=True)
    gt_dir.mkdir(parents=True, exist_ok=True)

    busy_n = (args.count + 1) // 2          # ~20-28 pieces
    for i in range(1, args.count + 1):
        rng_seed = f"{args.seed}:{i}"
        total_range = (20, 28) if i <= busy_n else (8, 14)
        board, turn, ok = generate_position(rng_seed, total_range)
        stem = f"chess-{args.seed}{i}"
        img = render_board(board, turn)
        img.save(img_dir / f"{stem}.png")
        gt = build_gt(board, turn, rng_seed, f"{stem}.png", ok)
        (gt_dir / f"{stem}.json").write_text(
            json.dumps(gt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  {stem}: {len(gt['occupied_squares'])} pieces, turn {turn}"
              f"{'' if ok else ' (relaxed validation)'}")
    print(f"wrote {args.count} images + GT files to {pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
