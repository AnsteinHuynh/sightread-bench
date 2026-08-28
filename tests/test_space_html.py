"""Unit tests for tools/build_space_html.py (multi-game Space builder).

The builder is a repo tool, imported here by path. Its per-game math
(accuracy, F1, flip rate, bars) is exercised on synthetic rows; pack-meta
loading is exercised against the real mahjong pack.yaml."""

import importlib.util
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location(
    "build_space_html", REPO / "tools" / "build_space_html.py")
bsw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bsw)


def make_row(model, image, run, ok, acc, fields, f1_fields,
             grounding="", local="False", latency="1000", cost="0.100000"):
    row = {"model": model, "provider": "test", "local": local, "image": image,
           "run": run, "ok": ok, "attempt": "1", "latency_ms": latency,
           "cost_usd": cost, "grounding_flags": grounding,
           "fields_correct": str(sum(fields.values())), "fields_total": str(len(fields)),
           "accuracy": acc}
    for f, v in fields.items():
        row[f] = str(v)
    for f in f1_fields:
        row[f"{f}_f1"] = "0.5000" if ok == "1" else ""
    return row


class TestPackMeta(unittest.TestCase):
    def test_mahjong_pack_meta(self):
        meta = bsw.load_pack_meta("mahjong")
        self.assertEqual(len(meta["fields"]), 22)
        self.assertEqual(meta["f1_fields"], ["hand"])
        self.assertEqual(meta["version"], "0.1.0")

    def test_short_version(self):
        self.assertEqual(bsw.short_version("0.1.0"), "0.1")
        self.assertEqual(bsw.short_version("1.2"), "1.2")

    def test_missing_pack_returns_none(self):
        self.assertIsNone(bsw.load_pack_meta("nosuchgame"))


class TestComputeModelRows(unittest.TestCase):
    FIELDS = {"hand": 1, "score": 1}
    F1 = ["hand"]

    def _rows(self):
        return [
            # model A: two clean runs on one image
            make_row("aaa", "img-1", "1", "1", "1.0000", self.FIELDS, self.F1),
            make_row("aaa", "img-1", "2", "1", "1.0000", self.FIELDS, self.F1),
            # model B: hand flips correct->incorrect between runs
            make_row("bbb", "img-1", "1", "1", "1.0000", self.FIELDS, self.F1),
            make_row("bbb", "img-1", "2", "1", "0.5000", {"hand": 0, "score": 1}, self.F1),
            # model C: failed call only
            make_row("ccc", "img-1", "1", "0", "", self.FIELDS, self.F1),
        ]

    def test_ranking_and_calls(self):
        rows = self._rows()
        out = bsw.compute_model_rows(rows, list(self.FIELDS), self.F1)
        self.assertEqual([m["model"] for m in out], ["aaa", "bbb", "ccc"])
        self.assertEqual(out[0]["calls"], "2/2")
        self.assertEqual(out[2]["calls"], "0/1")

    def test_flip_rate_counts_changed_cells(self):
        out = bsw.compute_model_rows(self._rows(), list(self.FIELDS), self.F1)
        b = out[1]
        # 2 (image, field) cells, one changed between runs -> 0.5
        self.assertAlmostEqual(b["flip"], 0.5)
        self.assertAlmostEqual(out[0]["flip"], 0.0)

    def test_f1_ignores_failed_calls(self):
        out = bsw.compute_model_rows(self._rows(), list(self.FIELDS), self.F1)
        self.assertAlmostEqual(out[0]["f1"], 0.5)
        self.assertEqual(out[2]["f1"], 0.0)

    def test_no_f1_fields_gives_none(self):
        rows = [make_row("aaa", "img-1", "1", "1", "1.0000", self.FIELDS, [])]
        out = bsw.compute_model_rows(rows, list(self.FIELDS), [])
        self.assertIsNone(out[0]["f1"])


class TestRenderSection(unittest.TestCase):
    def _meta(self, f1):
        fields = ["hand", "score"]
        return {"game": "minigame", "version": "0.1.0",
                "fields": fields, "f1_fields": ["hand"] if f1 else []}

    def _rows(self):
        return [make_row("aaa", "img-1", "1", "1", "1.0000",
                         {"hand": 1, "score": 1}, ["hand"] if True else [])]

    def test_f1_column_only_when_pack_has_f1(self):
        with_f1 = bsw.render_section(self._meta(True), self._rows())
        without = bsw.render_section(self._meta(False), self._rows())
        self.assertIn('<th class="num">F1</th>', with_f1)
        self.assertNotIn("F1</th>", without)

    def test_section_header_counts(self):
        out = bsw.render_section(self._meta(True), self._rows())
        self.assertIn("Minigame pack v0.1", out)
        self.assertIn("1 models", out)
        self.assertIn("1 screenshots", out)
        self.assertIn("1 calls", out)

    def test_no_ok_rows_renders_placeholder_bars(self):
        rows = [make_row("aaa", "img-1", "1", "0", "", {"hand": 0, "score": 0}, [])]
        out = bsw.render_section(self._meta(False), rows)
        self.assertIn("No successful calls yet", out)

    def test_dataset_link_derivation(self):
        links = bsw.render_dataset_links(
            [{"meta": {"game": "chess", "version": "0.1.0", "fields": [], "f1_fields": []}}])
        self.assertIn("https://huggingface.co/datasets/sightread-bench/chess-v0.1", links)


if __name__ == "__main__":
    unittest.main()
