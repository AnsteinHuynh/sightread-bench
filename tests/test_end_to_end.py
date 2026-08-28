"""End-to-end: load a real pack directory -> score a synthetic calls.jsonl ->
leaderboard.md with flip-rate column. Exercises pack loading, scoring,
dedupe-last-wins, cost, and report generation together."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from sightread.pack import check_pack, load_pack
from sightread.report import score_all, write_reports

REPO = Path(__file__).resolve().parents[1]

MINI_EXTRACT = '''def parse_response(text):
    import json
    return json.loads(text)
'''

MINI_PACK = """game: minigame
version: 0.1.0
prompt: prompt.md
extract: extract.py
fields:
  - {name: hand, type: multiset, f1: true}
  - {name: score, type: number}
grounding_traps:
  - {field: hand, flag: copied_example_hand, canonical: [a, b, c]}
"""


def write_response(hand, score):
    return json.dumps({"hand": hand, "score": score})


class TestEndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        pack_dir = self.tmp / "minigame"
        (pack_dir / "gt").mkdir(parents=True)
        (pack_dir / "prompt.md").write_text("extract state", encoding="utf-8")
        (pack_dir / "extract.py").write_text(MINI_EXTRACT, encoding="utf-8")
        (pack_dir / "pack.yaml").write_text(MINI_PACK, encoding="utf-8")
        (pack_dir / "gt" / "img1.json").write_text(
            json.dumps({"hand": ["a", "b", "d"], "score": 10}), encoding="utf-8")
        (pack_dir / "gt" / "img2.json").write_text(
            json.dumps({"hand": ["x", "y"], "score": 5}), encoding="utf-8")

        self.calls = self.tmp / "calls.jsonl"
        recs = [
            # model M1, img1, runs 1-2: run1 perfect, run2 flips score AND echoes decoy
            dict(model_label="M1", provider="p1", local=False, image="img1", run=1,
                 ok=True, attempt=1, latency_ms=1000,
                 called_at_utc="2026-08-26T02:00:00Z",
                 content=write_response(["a", "b", "d"], 10),
                 usage={"prompt_tokens": 100, "completion_tokens": 50}),
            dict(model_label="M1", provider="p1", local=False, image="img1", run=2,
                 ok=True, attempt=1, latency_ms=1100,
                 called_at_utc="2026-08-26T02:00:00Z",
                 content=write_response(["a", "b", "c"], 11),
                 usage={"prompt_tokens": 100, "completion_tokens": 50}),
            # duplicate of run2 (resume rerun) - later line must win
            dict(model_label="M1", provider="p1", local=False, image="img1", run=2,
                 ok=True, attempt=2, latency_ms=1200,
                 called_at_utc="2026-08-26T02:00:00Z",
                 content=write_response(["a", "b", "c"], 11),
                 usage={"prompt_tokens": 100, "completion_tokens": 50}),
            # M1, img2: hand F1 partial (1 of 2 + 1 hallucination)
            dict(model_label="M1", provider="p1", local=False, image="img2", run=1,
                 ok=True, attempt=1, latency_ms=900,
                 called_at_utc="2026-08-26T02:00:00Z",
                 content=write_response(["x", "z"], 5),
                 usage={"prompt_tokens": 100, "completion_tokens": 50}),
            # M2 local: perfect once
            dict(model_label="M2", provider="local", local=True, image="img1", run=1,
                 ok=True, attempt=1, latency_ms=5000,
                 called_at_utc="2026-08-26T02:00:00Z",
                 content=write_response(["a", "b", "d"], 10), usage=None),
            # M2 failed call: counted, not scored
            dict(model_label="M2", provider="local", local=True, image="img2", run=1,
                 ok=False, attempt=2, latency_ms=100,
                 called_at_utc="2026-08-26T02:00:00Z", content="", usage=None),
        ]
        with self.calls.open("w", encoding="utf-8") as fh:
            for r in recs:
                fh.write(json.dumps(r) + "\n")

        self.pack = load_pack(pack_dir)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_check_pack_reports_missing_images(self):
        problems = check_pack(self.pack)
        self.assertTrue(any("images/" in p for p in problems))

    def test_scoring(self):
        rows = score_all(self.pack, self.calls)
        self.assertEqual(len(rows), 5)  # dup collapsed; failed call still a row
        ok = {r["cs"].total for r in rows if r["cs"].ok}
        self.assertEqual(ok, {2})
        m1_img1 = [r for r in rows if r["call"]["image"] == "img1"
                   and r["call"]["model_label"] == "M1"]
        self.assertEqual(len(m1_img1), 2)  # runs 1+2, dedupe removed the extra
        self.assertEqual(sorted(r["call"]["run"] for r in m1_img1), [1, 2])
        # run2 echoed the decoy hand [a,b,c]
        r2 = next(r for r in m1_img1 if r["call"]["run"] == 2)
        self.assertIn("copied_example_hand", r2["cs"].grounding_flags)
        # img2 partial hand: F1 = 2/3
        r_img2 = next(r for r in rows if r["call"]["image"] == "img2"
                      and r["call"]["model_label"] == "M1")
        self.assertAlmostEqual(r_img2["cs"].f1s["hand"], 0.5, places=3)  # prec 1/2, rec 1/2

    def test_reports(self):
        rows = score_all(self.pack, self.calls)
        csv_path, md_path = write_reports(self.pack, rows, self.tmp)
        md = md_path.read_text(encoding="utf-8")
        self.assertIn("SightRead leaderboard - minigame", md)
        self.assertIn("Flip rate", md)
        self.assertIn("`M1`", md)
        csv = csv_path.read_text(encoding="utf-8")
        self.assertIn("copied_example_hand", csv)
        self.assertIn("local-gpu", csv)  # M2 cost regime

    def test_flip_rate_detected(self):
        rows = score_all(self.pack, self.calls)
        # M1 img1: hand flipped a<->c across runs? run1 [a,b,d] vs run2 [a,b,c]: yes
        from sightread.report import _field_flip_rate
        rate = _field_flip_rate(self.pack, rows, "M1")
        self.assertGreater(rate, 0.0)


if __name__ == "__main__":
    unittest.main()
