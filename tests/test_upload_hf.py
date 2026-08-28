"""Unit tests for tools/upload_hf.py (staging + derivation only, no network).

Exercises the publishable-set logic against the real chess pack: which files
get staged, image refusal, and the dataset repo-id derivation from pack.yaml."""

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location(
    "upload_hf", REPO_ROOT / "tools" / "upload_hf.py")
uhf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(uhf)


class TestDefaultRepoId(unittest.TestCase):
    def test_chess_derivation(self):
        self.assertEqual(uhf.default_repo_id({"game": "chess", "version": "0.1.0"}),
                         "sightread-bench/chess-v0.1")

    def test_mahjong_derivation(self):
        self.assertEqual(uhf.default_repo_id({"game": "mahjong", "version": "0.1.0"}),
                         "sightread-bench/mahjong-v0.1")


class TestStagePack(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sightread-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_stages_real_chess_pack(self):
        staging = self.tmp / "staging"
        staging.mkdir()
        uhf.stage_pack(REPO_ROOT / "packs" / "chess", staging)
        self.assertTrue((staging / "pack.yaml").is_file())
        self.assertTrue((staging / "prompt.md").is_file())
        self.assertTrue((staging / "README.md").is_file())
        gt = sorted(p.name for p in (staging / "gt").glob("*.json"))
        self.assertEqual(len(gt), 6)
        # never any images in the staged set
        self.assertEqual([p.name for p in staging.rglob("*")
                          if p.suffix.lower() in uhf.FORBIDDEN_SUFFIXES], [])

    def test_refuses_missing_dataset_card(self):
        pack = self.tmp / "thinpack"
        (pack / "gt").mkdir(parents=True)
        (pack / "pack.yaml").write_text("game: x\nversion: 0.1.0\nprompt: prompt.md\n")
        (pack / "prompt.md").write_text("p")
        (pack / "gt" / "a.json").write_text("{}")
        with self.assertRaises(SystemExit):
            uhf.stage_pack(pack, self.tmp / "out")

    def test_refuses_empty_gt(self):
        pack = self.tmp / "emptypack"
        (pack / "gt").mkdir(parents=True)
        (pack / "pack.yaml").write_text("game: x\nversion: 0.1.0\nprompt: prompt.md\n")
        (pack / "prompt.md").write_text("p")
        (pack / "DATASET_CARD.md").write_text("c")
        with self.assertRaises(SystemExit):
            uhf.stage_pack(pack, self.tmp / "out")

    def test_refuses_non_pack_directory(self):
        with self.assertRaises(SystemExit):
            uhf.stage_pack(self.tmp / "nope", self.tmp / "out")


class TestMainArgv(unittest.TestCase):
    def test_no_args_returns_usage_error(self):
        self.assertEqual(uhf.main([]), 2)


if __name__ == "__main__":
    unittest.main()
