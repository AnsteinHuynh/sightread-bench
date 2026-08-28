import unittest

from sightread.fields import (field_equal, mapping_equal, multiset_equal,
                              multiset_f1, normalize_text, sequence_equal,
                              structure_equal)


class TestText(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(normalize_text('Friendly Match —  "Novice Room" '), "friendly match - novice room")
        self.assertEqual(normalize_text(None), "")

    def test_text_equal_variants(self):
        self.assertTrue(field_equal("text", "Friendly Match", "friendly  match"))
        self.assertFalse(field_equal("text", "Friendly Match", ""))
        self.assertFalse(field_equal("text", "x", None))


class TestMultiset(unittest.TestCase):
    def test_order_irrelevant(self):
        self.assertTrue(multiset_equal(["1m", "2m", "1m"], ["1m", "1m", "2m"]))
        self.assertFalse(multiset_equal(["1m", "2m"], ["1m", "1m"]))

    def test_field_equal_dispatch(self):
        self.assertTrue(field_equal("multiset", ["a", "b"], ["b", "a"]))
        self.assertFalse(field_equal("multiset", None, []))

    def test_f1_perfect_and_empty(self):
        self.assertEqual(multiset_f1(["1m", "2m"], ["2m", "1m"]), 1.0)
        self.assertEqual(multiset_f1([], []), 1.0)

    def test_f1_partial(self):
        # 1 match of 3 vs 3, 1 hallucinated: prec 2/3, rec 2/3 -> F1 2/3
        self.assertAlmostEqual(multiset_f1(["1m", "2m", "3m"], ["1m", "2m", "9s"]),
                               2 / 3, places=3)

    def test_f1_disjoint(self):
        self.assertEqual(multiset_f1(["1m"], ["9s"]), 0.0)


class TestSequence(unittest.TestCase):
    def test_order_matters(self):
        self.assertTrue(sequence_equal(["1m", "2m"], ["1m", "2m"]))
        self.assertFalse(sequence_equal(["1m", "2m"], ["2m", "1m"]))
        self.assertTrue(field_equal("sequence", [], []))


class TestNumberEnum(unittest.TestCase):
    def test_number(self):
        self.assertTrue(field_equal("number", 25000, 25000))
        self.assertTrue(field_equal("number", 25000.0, 25000))
        self.assertFalse(field_equal("number", None, 25000))
        self.assertFalse(field_equal("number", "abc", 5))

    def test_enum(self):
        self.assertTrue(field_equal("enum", "East", "east"))
        self.assertFalse(field_equal("enum", "east", "south"))
        self.assertFalse(field_equal("enum", None, "east"))


class TestMappingStructure(unittest.TestCase):
    def test_mapping(self):
        self.assertTrue(mapping_equal({"e4": "wP"}, {"e4": "wp"}))
        self.assertFalse(mapping_equal({"e4": "wP"}, {"e5": "wP"}))

    def test_structure_order_insensitive_lists(self):
        gt = {"actions": ["pon"], "tiles": ["3s", "5s"]}
        pred = {"tiles": ["5s", "3s"], "actions": ["pon"]}
        self.assertTrue(structure_equal(gt, pred))
        self.assertTrue(field_equal("structure", gt, pred))
        self.assertFalse(field_equal("structure", gt, {"actions": [], "tiles": []}))


if __name__ == "__main__":
    unittest.main()
