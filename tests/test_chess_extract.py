import importlib.util
import unittest
from pathlib import Path

from sightread.scoring import FieldSpec, score_call

PACK_DIR = Path(__file__).resolve().parents[1] / "packs" / "chess"
_spec = importlib.util.spec_from_file_location("chesst", PACK_DIR / "extract.py")
cx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cx)


class TestTokens(unittest.TestCase):
    def test_square(self):
        self.assertEqual(cx.normalize_square("E4"), "e4")
        self.assertEqual(cx.normalize_square("e-4"), "e4")
        self.assertIsNone(cx.normalize_square("e9"))
        self.assertIsNone(cx.normalize_square("e"))

    def test_piece(self):
        self.assertEqual(cx.normalize_piece("White Pawn"), "white-pawn")
        self.assertEqual(cx.normalize_piece("BLACK-KING"), "black-king")
        self.assertEqual(cx.normalize_piece("wQ"), "white-queen")
        self.assertEqual(cx.normalize_piece("b n"), "black-knight")
        self.assertIsNone(cx.normalize_piece("red-queen"))


GOOD = """turn: white
occupied squares:
d5: white-king
e4: white-pawn
e5: black-pawn
e6: black-rook
white king square: d5
black king square: e6
white piece count: 2
black piece count: 2
white pawn count: 1
black pawn count: 1
rank 1 pieces: none
a-file count: 0
"""


class TestParseResponse(unittest.TestCase):
    def test_normal_lines(self):
        p = cx.parse_response(GOOD)
        self.assertEqual(p["turn"], "white")
        self.assertEqual(p["occupied_squares"],
                         {"d5": "white-king", "e4": "white-pawn",
                          "e5": "black-pawn", "e6": "black-rook"})
        self.assertEqual(p["white_king_square"], "d5")
        self.assertEqual(p["black_king_square"], "e6")
        self.assertEqual(p["white_piece_count"], 2)
        self.assertEqual(p["black_pawn_count"], 1)
        self.assertEqual(p["rank_1_pieces"], [])
        self.assertEqual(p["a_file_count"], 0)

    def test_dashed_and_cased_keys(self):
        text = ("Turn - Black\n"
                "White_King_Square: G2\n"
                "white king square: g2\n"
                "BLACK KING SQUARE - b8\n"
                "White Piece Count: 4\n"
                "Black piece count is 6\n"
                "white pawn count: 1\n"
                "Black_Pawn_Count - 3\n"
                "Rank 1 Pieces: white-rook, White-King\n"
                "a-file count: 2")
        p = cx.parse_response(text)
        self.assertEqual(p["turn"], "black")
        self.assertEqual(p["white_king_square"], "g2")
        self.assertEqual(p["black_king_square"], "b8")
        self.assertEqual(p["white_piece_count"], 4)
        self.assertEqual(p["black_piece_count"], 6)
        self.assertEqual(p["black_pawn_count"], 3)
        self.assertEqual(p["rank_1_pieces"], ["white-rook", "white-king"])
        self.assertEqual(p["a_file_count"], 2)

    def test_prose_counts(self):
        text = ("white to move\n"
                "white has 5 pieces and 3 pawns total; black has 7 pieces "
                "with 4 pawns.\n")
        p = cx.parse_response(text)
        self.assertEqual(p["turn"], "white")
        self.assertEqual(p["white_piece_count"], 5)
        self.assertEqual(p["white_pawn_count"], 3)
        self.assertEqual(p["black_piece_count"], 7)
        self.assertEqual(p["black_pawn_count"], 4)

    def test_missing_occupied_section_is_empty(self):
        p = cx.parse_response("turn: white\nwhite king square: e1")
        self.assertEqual(p["occupied_squares"], {})

    def test_occupied_entry_variants(self):
        text = ("occupied squares:\n"
                "E4 = White Pawn\n"
                "h7 - bP\n"
                "a1: wR")
        p = cx.parse_response(text)
        self.assertEqual(p["occupied_squares"],
                         {"e4": "white-pawn", "h7": "black-pawn",
                          "a1": "white-rook"})

    def test_derived_fields_from_board_map(self):
        # counts/kings/rank-1/a-file derived from occupied_squares when absent
        text = ("turn: black\n"
                "occupied squares:\n"
                "a1: white-rook\n"
                "e1: white-king\n"
                "a4: white-pawn\n"
                "d8: black-king\n"
                "a7: black-pawn\n")
        p = cx.parse_response(text)
        self.assertEqual(p["white_piece_count"], 3)
        self.assertEqual(p["black_piece_count"], 2)
        self.assertEqual(p["white_pawn_count"], 1)
        self.assertEqual(p["black_pawn_count"], 1)
        self.assertEqual(p["white_king_square"], "e1")
        self.assertEqual(p["black_king_square"], "d8")
        self.assertEqual(sorted(p["rank_1_pieces"]), ["white-king", "white-rook"])
        self.assertEqual(p["a_file_count"], 3)


class TestGroundingTrap(unittest.TestCase):
    DECOY = cx.STARTING_POSITION
    TRAP = [{"field": "occupied_squares", "flag": "copied_starting_position",
             "canonical": DECOY}]
    SPECS = [FieldSpec(name="occupied_squares", type="mapping")]

    def test_starting_position_echo_detected(self):
        # a model regurgitating the prompt's example (or its memorized
        # starting position) instead of reading the image
        p = cx.parse_response(
            "turn: white\noccupied squares:\n" +
            "\n".join(f"{sq}: {pc}" for sq, pc in self.DECOY.items()))
        self.assertTrue(cx.is_standard_starting_position(p["occupied_squares"]))
        cs = score_call(self.SPECS, {"occupied_squares": {"e4": "white-pawn"}},
                        p, self.TRAP)
        self.assertIn("copied_starting_position", cs.grounding_flags)

    def test_honest_read_not_flagged(self):
        p = {"occupied_squares": {"e4": "white-pawn", "d5": "white-king",
                                  "e6": "black-king", "h8": "black-rook"}}
        cs = score_call(self.SPECS, p, p, self.TRAP)
        self.assertEqual(cs.grounding_flags, [])
        self.assertEqual(cs.correct, 1)


if __name__ == "__main__":
    unittest.main()
