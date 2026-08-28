import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import chess

from sightread.pack import check_pack, load_pack

REPO = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("render_chess", REPO / "tools" / "render_chess.py")
rc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rc)

SEED = "20260828:4"


class TestPlayoutPosition(unittest.TestCase):
    def test_seed_reproducible(self):
        b1 = rc.playout_position(SEED, (8, 14))
        b2 = rc.playout_position(SEED, (8, 14))
        self.assertEqual(b1.fen(), b2.fen())

    def test_positions_are_reachable_legal_games(self):
        for seed in ("s1", "s2", "s3"):
            for rng in ((20, 28), (8, 14)):
                board = rc.playout_position(f"{seed}:{rng}", rng)
                # fully valid, non-terminal, mid-game (real plies were played)
                self.assertTrue(board.is_valid())
                self.assertFalse(board.is_game_over())
                self.assertGreater(board.fullmove_number, 1)
                # piece count within the requested band
                n = len(board.piece_map())
                self.assertLessEqual(rng[0], n)
                self.assertGreaterEqual(rng[1], n)
                # kings present, not adjacent, never capturable
                wk, bk = board.king(chess.WHITE), board.king(chess.BLACK)
                self.assertIsNotNone(wk)
                self.assertIsNotNone(bk)
                self.assertGreater(max(abs(chess.square_file(wk) - chess.square_file(bk)),
                                       abs(chess.square_rank(wk) - chess.square_rank(bk))), 1)
                # pawns only on ranks 2-7, at most 8 per side (legal play guarantees
                # this; asserted so a generator regression cannot slip through)
                pawns = {chess.WHITE: 0, chess.BLACK: 0}
                for sq, piece in board.piece_map().items():
                    if piece.piece_type == chess.PAWN:
                        self.assertIn(chess.square_rank(sq) + 1, (2, 3, 4, 5, 6, 7))
                        pawns[piece.color] += 1
                self.assertLessEqual(pawns[chess.WHITE], 8)
                self.assertLessEqual(pawns[chess.BLACK], 8)
                # side NOT to move is not in check
                mover = board.turn
                self.assertFalse(board.is_attacked_by(mover, board.king(not mover)))
                # castling rights are genuine (no phantoms)
                self.assertEqual(board.castling_rights, board.clean_castling_rights())

    def test_bishops_never_suspicious(self):
        # every side with 2 bishops must show one light + one dark square
        # UNLESS a promotion produced the extra - allowed only because the
        # playout guarantees reachability; still, v0.2 seeds must be clean
        for seed in ("s1", "s2", "s3", "s4"):
            board = rc.playout_position(f"{seed}", (20, 28))
            for side in (chess.WHITE, chess.BLACK):
                bishops = [sq for sq, p in board.piece_map().items()
                           if p.piece_type == chess.BISHOP and p.color == side]
                if len(bishops) > 1:
                    shades = {(chess.square_file(sq) + chess.square_rank(sq)) % 2
                              for sq in bishops}
                    self.assertEqual(len(shades), 2,
                                     f"same-color bishop pair without provenance in seed {seed}")


class TestRenderDeterminism(unittest.TestCase):
    def test_same_seed_identical_png_bytes(self):
        outs = []
        for _ in range(2):
            tmp = Path(tempfile.mkdtemp())
            try:
                rc.main(["--out", str(tmp), "--count", "1", "--seed", "777"])
                outs.append((tmp / "images" / "chess-7771.png").read_bytes())
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(outs[0], outs[1])
        self.assertTrue(outs[0])


class TestGroundTruthConsistency(unittest.TestCase):
    GT_DIR = REPO / "packs" / "chess" / "gt"

    def test_gt_matches_fen(self):
        gt_files = sorted(self.GT_DIR.glob("*.json"))
        self.assertGreaterEqual(len(gt_files), 6)
        for gtf in gt_files:
            with self.subTest(gt=gtf.name):
                gt = json.loads(gtf.read_text(encoding="utf-8"))
                board = chess.Board(gt["fen"])
                # the recorded position is a legal, non-terminal mid-game state
                self.assertTrue(board.is_valid())
                self.assertFalse(board.is_game_over())
                self.assertEqual("white" if board.turn == chess.WHITE else "black",
                                 gt["turn"])
                # re-derive the GT fields from the FEN and compare
                self.assertEqual(gt["occupied_squares"], rc.build_gt(
                    board, gt["turn"], gt["seed"], gt["image"])["occupied_squares"])
                self.assertEqual(gt["white_piece_count"],
                                 sum(1 for p in board.piece_map().values() if p.color))
                self.assertEqual(gt["black_piece_count"],
                                 sum(1 for p in board.piece_map().values() if not p.color))
                self.assertEqual(gt["white_king_square"],
                                 chess.square_name(board.king(chess.WHITE)))
                self.assertEqual(gt["black_king_square"],
                                 chess.square_name(board.king(chess.BLACK)))
                self.assertEqual(gt["a_file_count"],
                                 sum(1 for s in board.piece_map()
                                     if chess.square_file(s) == 0))
                rank1 = sorted(rc.TOKEN[(p.piece_type, p.color)]
                               for s, p in board.piece_map().items()
                               if chess.square_rank(s) == 0)
                self.assertEqual(gt["rank_1_pieces"], rank1)
                # no GT may be the standard starting position (decoy-only)
                self.assertFalse(cx_is_starting(gt))

    def test_no_gt_is_decoy_starting_position(self):
        # covered above via cx_is_starting; keep an explicit named test
        for gtf in sorted(self.GT_DIR.glob("*.json")):
            gt = json.loads(gtf.read_text(encoding="utf-8"))
            self.assertNotEqual(len(gt["occupied_squares"]), 32,
                                f"{gtf.name} looks like a full starting position")


def cx_is_starting(gt: dict) -> bool:
    ext = importlib.util.spec_from_file_location(
        "chesst_gt", REPO / "packs" / "chess" / "extract.py")
    m = importlib.util.module_from_spec(ext)
    ext.loader.exec_module(m)
    return m.is_standard_starting_position(gt["occupied_squares"])


class TestPackLoads(unittest.TestCase):
    def test_load_and_check(self):
        pack = load_pack(REPO / "packs" / "chess")
        self.assertEqual(pack.name, "chess")
        self.assertEqual(len(pack.specs), 10)
        self.assertEqual(pack.meta["version"], "0.2.0")
        problems = check_pack(pack)
        # images are gitignored (regenerated locally); on a fresh clone only
        # image-absence problems are allowed
        allowed = [p for p in problems if "images/" in p or "no matching image" in p]
        self.assertEqual(problems, allowed, f"unexpected problems: {problems}")


if __name__ == "__main__":
    unittest.main()
