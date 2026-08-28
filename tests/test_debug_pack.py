"""Unit tests for tools/debug_pack.py (local debug view builder).

Covers the generic GT renderer, the state card (including the missing-image
placeholder), and a full build against the real chess pack."""

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location(
    "debug_pack", REPO_ROOT / "tools" / "debug_pack.py")
dbg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dbg)


class TestRenderValue(unittest.TestCase):
    def test_scalar_is_escaped(self):
        out = dbg.render_value("<b>&x</b>")
        self.assertIn("&lt;b&gt;&amp;x&lt;/b&gt;", out)
        self.assertNotIn("<b>", out)

    def test_dict_renders_table(self):
        out = dbg.render_value({"a2": "white-pawn"})
        self.assertIn("<table>", out)
        self.assertIn("a2", out)
        self.assertIn("white-pawn", out)

    def test_scalar_list_renders_inline(self):
        self.assertIn("a, b, c", dbg.render_value(["a", "b", "c"]))

    def test_nested_list_renders_bullets(self):
        out = dbg.render_value([{"k": 1}, {"k": 2}])
        self.assertIn("<ul>", out)
        self.assertEqual(out.count("<li>"), 2)

    def test_none_and_empty_string_are_visible(self):
        self.assertIn("null", dbg.render_value(None))
        self.assertIn("empty string", dbg.render_value(""))


class TestRenderStateCard(unittest.TestCase):
    def test_missing_image_renders_placeholder(self):
        out = dbg.render_state_card("s1", None, {"turn": "white"}, ["turn"])
        self.assertIn("IMAGE MISSING", out)
        self.assertNotIn("<img", out)

    def test_spec_fields_and_provenance_are_separated(self):
        gt = {"turn": "white", "fen": "x", "seed": "1"}
        out = dbg.render_state_card("s1", "images/s1.png", gt, ["turn"])
        self.assertIn("<img", out)
        self.assertIn("provenance", out)
        self.assertLess(out.index("turn"), out.index("provenance"))

    def test_gt_key_missing_from_spec_is_not_crash(self):
        out = dbg.render_state_card("s1", None, {"unknown_field": 3}, ["turn"])
        self.assertIn("unknown_field", out)


class TestBuildDebugView(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sightread-debug-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_chess_build_complete(self):
        out = dbg.build_debug_view(REPO_ROOT / "packs" / "chess", self.tmp)
        self.assertEqual(out.name, "chess")
        self.assertTrue((out / "index.html").is_file())
        self.assertEqual(len(list((out / "images").glob("*.png"))), 6)
        gts = sorted((out / "gt").glob("*.json"))
        self.assertEqual(len(gts), 6)
        state = json.loads(gts[0].read_text(encoding="utf-8"))
        self.assertIn("occupied_squares", state)
        page = (out / "index.html").read_text(encoding="utf-8")
        self.assertIn(gts[0].stem, page)          # current stems referenced
        self.assertIn("occupied_squares", page)
        self.assertIn("copied_starting_position", page)
        # self-contained: images referenced relatively, no absolute paths
        self.assertIn('src="images/', page)

    def test_rebuild_removes_stale_states(self):
        out = dbg.build_debug_view(REPO_ROOT / "packs" / "chess", self.tmp)
        stale_img = out / "images" / "chess-OLD1.png"
        stale_gt = out / "gt" / "chess-OLD1.json"
        stale_img.write_bytes(b"stale")
        stale_gt.write_text("{}")
        dbg.build_debug_view(REPO_ROOT / "packs" / "chess", self.tmp)
        self.assertFalse(stale_img.exists())
        self.assertFalse(stale_gt.exists())

    def test_rebuild_is_deterministic(self):
        first = dbg.build_debug_view(REPO_ROOT / "packs" / "chess", self.tmp)
        second = dbg.build_debug_view(REPO_ROOT / "packs" / "chess", self.tmp)
        self.assertEqual(first, second)
        self.assertTrue((second / "index.html").is_file())

    def test_root_index_links_games(self):
        out = dbg.build_debug_view(REPO_ROOT / "packs" / "chess", self.tmp)
        dbg.write_root_index([out], self.tmp)
        root = (self.tmp / "index.html").read_text(encoding="utf-8")
        self.assertIn("chess/index.html", root)


if __name__ == "__main__":
    unittest.main()
