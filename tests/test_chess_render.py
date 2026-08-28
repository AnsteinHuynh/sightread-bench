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

SEED = "20260901:4"


class TestGeneratePosition(unittest.TestCase):
    def test_seed_reproducible(self):
        b1, t1, ok1 = rc.generate_position(SEED, (8, 14))
        b2, t2, ok2 = rc.generate_position(SEED, (8, 14))
        self.assertEqual(b1.fen(), b2.fen())
        self.assertEqual(t1, t2)
        self.assertEqual(ok1, ok2)

    def test_legality_rules(self):
        for seed in ("s1", "s2", "s3"):
            for rng in ((20, 28), (8, 14)):
                board, turn, _ = rc.generate_position(f"{seed}:{rng}", rng)
                wk, bk = board.king(chess.WHITE), board.king(chess.BLACK)
                self.assertIsNotNone(wk)
                self.assertIsNotNone(bk)
                # kings not adjacent
                self.assertGreater(max(abs(chess.square_file(wk) - chess.square_file(bk)),
                                       abs(chess.square_rank(wk) - chess.square_rank(bk))), 1)
                # pawns only on ranks 2-7, at most 8 per side
                for sq, piece in board.piece_map().items():
                    if piece.piece_type == chess.PAWN:
                        self.assertIn(chess.square_rank(sq) + 1, (2, 3, 4, 5, 6, 7))
                for color in (chess.WHITE, chess.BLACK):
                    self.assertLessEqual(
                        sum(1 for p in board.piece_map().values()
                            if p.piece_type == chess.PAWN and p.color == color), 8)
                # total pieces within the requested range
                self.assertLessEqual(rng[0], len(board.piece_map()))
                self.assertGreaterEqual(rng[1], len(board.piece_map()))
                # side NOT to move is not in check
                mover = chess.WHITE if turn == "white" else chess.BLACK
                opp_king = board.king(not mover)
                self.assertFalse(board.is_attacked_by(mover, opp_king))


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
        problems = check_pack(pack)
        # images are gitignored (regenerated locally); on a fresh clone only
        # image-absence problems are allowed
        allowed = [p for p in problems if "images/" in p or "no matching image" in p]
        self.assertEqual(problems, allowed, f"unexpected problems: {problems}")


if __name__ == "__main__":
    unittest.main()
