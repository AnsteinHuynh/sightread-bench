import importlib.util
import unittest
from pathlib import Path

from sightread.scoring import FieldSpec, score_call

PACK_DIR = Path(__file__).resolve().parents[1] / "packs" / "mahjong"
_spec = importlib.util.spec_from_file_location("mjt", PACK_DIR / "extract.py")
mj = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mj)


class TestParseTiles(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(mj.parse_tiles("1m 2p 3s"), ["1m", "2p", "3s"])

    def test_red_five_variants(self):
        cases = [("Red5m", ["0m"]), ("red 5m", ["0m"]), ("0p", ["0p"]),
                 ("5-man (red fives)", ["0m"]),
                 # "(red 5s)" is first consumed by the red\s*5 rule -> "2s (0s)";
                 # then the whole parenthesized group is dropped by token cleanup,
                 # exactly as in the original JS parser (verified behavior)
                 ("2s (red 5s)", ["2s"])]
        for text, want in cases:
            with self.subTest(text=text):
                self.assertEqual(mj.parse_tiles(text), want)

    def test_word_suits(self):
        self.assertEqual(mj.parse_tiles("3 pin 7 sou 1 man"), ["3p", "7s", "1m"])

    def test_dora_suffix_stripped(self):
        self.assertEqual(mj.parse_tiles("1sDora"), ["1s"])
        self.assertEqual(mj.normalize_tile_token("westDora"), "west")

    def test_word_suit_dashes(self):
        # dash unification feeds the word-suit rule ("3-man" style), as in the original
        self.assertEqual(mj.parse_tiles("4-sou 3-man"), ["4s", "3m"])

    def test_garbage_ignored(self):
        self.assertEqual(mj.parse_tiles("hand is: ??? 5m."), ["5m"])


class TestHelpers(unittest.TestCase):
    def test_wind_of(self):
        self.assertEqual(mj.wind_of("Seat: East Wind"), "east")
        self.assertEqual(mj.wind_of("player (N)"), "north")
        self.assertIsNone(mj.wind_of("no wind here"))

    def test_points_of(self):
        self.assertEqual(mj.points_of("East wind, 25,000 points"), 25000)
        self.assertIsNone(mj.points_of("4 tiles left"))

    def test_canonical_call(self):
        self.assertEqual(mj.canonical_call("none"), {"actions": [], "tiles": []})
        c = mj.canonical_call("ponned 3s (3s 3s)")
        self.assertEqual(c["actions"], ["pon"])
        self.assertIn("3s", c["tiles"])


class TestParseResponse(unittest.TestCase):
    SAMPLE = """## Seats
- Me myself: East wind, 25,000 points
- Person to the right: South wind, 31,400 points
- Person to the left: West wind, 18,200 points
- Person to the top (across): North wind, 25,400 points

## Dora
- Dora indicator: 6p -> dora is 7p

## Round
- Round count: East 1, 70 tiles left

## Room information
- "Friendly Match, Novice Room"

## Hand
- Hand: 1m 2m 3m 4m 5m 6m 7m 8m 9m 1s 2s 3s 4s 5s

## Discards
- Person to the right: south 9s 5m
- Person to the left: no tiles
- Person to the top: 2p 8m

## Calls
- Me myself: none
- Person to the right: none
- Person to the left: none
- Person to the top: pon of 3s
"""

    def setUp(self):
        self.p = mj.parse_response(self.SAMPLE)

    def test_seats(self):
        self.assertEqual(self.p["seat_me_wind"], "east")
        self.assertEqual(self.p["seat_me_points"], 25000)
        self.assertEqual(self.p["seat_top_wind"], "north")
        self.assertEqual(self.p["seat_left_points"], 18200)

    def test_dora(self):
        self.assertEqual(self.p["dora_indicator"], "6p")
        self.assertEqual(self.p["dora_value"], "7p")

    def test_round(self):
        self.assertEqual(self.p["round_wind"], "east")
        self.assertEqual(self.p["round_num"], 1)
        self.assertEqual(self.p["tiles_left"], 70)

    def test_room(self):
        # faithful port: inline quotes are kept at parse time and stripped by
        # text normalization at SCORE time (same as the original JS pipeline)
        self.assertEqual(self.p["room"], '"Friendly Match, Novice Room"')

    def test_hand_multiset(self):
        self.assertEqual(len(self.p["hand"]), 14)
        self.assertEqual(sorted(self.p["hand"])[0], "1m")

    def test_discards_ordered(self):
        self.assertEqual(self.p["disc_left"], [])
        self.assertEqual(self.p["disc_right"], ["south", "9s", "5m"])

    def test_calls(self):
        self.assertEqual(self.p["call_me"], {"actions": [], "tiles": []})
        self.assertEqual(self.p["call_top"]["actions"], ["pon"])

    def test_full_field_coverage(self):
        missing = [f for f in (
            "seat_me_wind seat_me_points seat_right_wind seat_right_points "
            "seat_left_wind seat_left_points seat_top_wind seat_top_points "
            "dora_indicator dora_value round_wind round_num tiles_left room hand "
            "disc_right disc_left disc_top call_me call_right call_left call_top"
        ).split() if f not in self.p]
        self.assertEqual(missing, [])


class TestFallbackFill(unittest.TestCase):
    def test_prose_recovery(self):
        text = ("Looking at the board, the dora is 2m. The hand seems to be "
                "1m 2m 3m 4m 5m 6m 7m 8m 9m 1p 2p 3p 4p. No one has called pon "
                "or chii. 52 tiles remaining in the wall. Round: south 3.")
        p = mj.parse_response(text)
        self.assertEqual(p["dora_value"], "2m")
        # fallback grabs the longest tile line: dora "2m." + 13 hand tiles +
        # "south" (wind words count as tokens - a documented fallback looseness)
        self.assertEqual(len(p["hand"]), 15)
        self.assertEqual(p["tiles_left"], 52)
        self.assertEqual(p["round_wind"], "south")
        self.assertEqual(p["round_num"], 3)
        self.assertEqual(p["call_me"], {"actions": [], "tiles": []})

    def test_markdown_table(self):
        text = "| Field | Value |\n| --- | --- |\n| Hand | 1m 2m 3m 4m 5m 6m 7m 8m 9m 1s 2s 3s 4s 5s |\n| Dora indicator | 6p |\n"
        p = mj.parse_response(text)
        self.assertEqual(len(p["hand"]), 14)
        self.assertEqual(p["dora_indicator"], "6p")


class TestGroundingTrap(unittest.TestCase):
    DECOY = ["1m", "2m", "3m", "1p", "2p", "3p", "1s", "2s", "3s",
             "north", "south", "west", "north", "R"]
    TRAP = [{"field": "hand", "flag": "copied_example_hand", "canonical": DECOY}]
    SPECS = [FieldSpec(name="hand", type="multiset", f1=True)]

    def test_echo_detected(self):
        p = {"hand": list(self.DECOY)}
        cs = score_call(self.SPECS, {"hand": ["9m"] * 14}, p, self.TRAP)
        self.assertIn("copied_example_hand", cs.grounding_flags)

    def test_honest_read_not_flagged(self):
        p = {"hand": ["1m", "1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m",
                      "9m", "1s", "1s", "1s", "2s"]}
        cs = score_call(self.SPECS, {"hand": p["hand"]}, p, self.TRAP)
        self.assertEqual(cs.grounding_flags, [])
        self.assertEqual(cs.correct, 1)


if __name__ == "__main__":
    unittest.main()
