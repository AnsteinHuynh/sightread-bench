"""Credential plumbing: .env loading + api_key_env resolution.

The run command must fail fast on unresolvable keys BEFORE any HTTP
traffic (and before any money is spent), so run_pack resolves every
model's secret up front.
"""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sightread import runner
from sightread.runner import load_env_file, resolve_api_key, resolve_api_keys

MINI_PACK = """game: minigame
version: 0.1.0
prompt: prompt.md
extract: extract.py
fields:
  - {name: score, type: number}
"""

MINI_EXTRACT = '''def parse_response(text):
    import json
    return json.loads(text)
'''


class TestLoadEnvFile(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_missing_file_is_noop(self):
        self.assertEqual(load_env_file(self.tmp / "nope.env"), {})

    def test_loads_pairs_skips_comments_and_blanks(self):
        f = self.tmp / ".env"
        f.write_text(
            "# comment\n"
            "\n"
            "A_KEY=alpha\n"
            "  B_KEY = beta \n"
            "no_equals_line\n"
            'C_KEY="gamma"\n'
            "D_KEY='delta'\n",
            encoding="utf-8")
        for k in ("A_KEY", "B_KEY", "C_KEY", "D_KEY"):
            os.environ.pop(k, None)
        try:
            loaded = load_env_file(f)
            self.assertEqual(loaded["A_KEY"], "alpha")
            self.assertEqual(loaded["B_KEY"], "beta")
            self.assertEqual(loaded["C_KEY"], "gamma")   # quotes stripped
            self.assertEqual(loaded["D_KEY"], "delta")
            self.assertEqual(os.environ["A_KEY"], "alpha")
        finally:
            for k in ("A_KEY", "B_KEY", "C_KEY", "D_KEY"):
                os.environ.pop(k, None)

    def test_real_env_wins(self):
        f = self.tmp / ".env"
        f.write_text("SR_TEST_VAR=from_file\n", encoding="utf-8")
        os.environ["SR_TEST_VAR"] = "from_env"
        try:
            loaded = load_env_file(f)
            self.assertEqual(loaded["SR_TEST_VAR"], "from_env")
        finally:
            os.environ.pop("SR_TEST_VAR", None)


class TestResolveApiKey(unittest.TestCase):
    def test_env_var_beats_literal(self):
        cfg = {"label": "m", "api_key_env": "SR_TEST_VAR", "api_key": "literal"}
        with mock.patch.dict(os.environ, {"SR_TEST_VAR": "envvalue"}):
            self.assertEqual(resolve_api_key(cfg), "envvalue")

    def test_missing_env_raises_naming_model_and_var(self):
        cfg = {"label": "vision-1", "api_key_env": "SR_MISSING_VAR"}
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(KeyError) as cm:
                resolve_api_key(cfg)
        self.assertIn("vision-1", str(cm.exception))
        self.assertIn("SR_MISSING_VAR", str(cm.exception))

    def test_literal_fallback_and_default(self):
        self.assertEqual(resolve_api_key({"label": "m", "api_key": "abc"}), "abc")
        self.assertEqual(resolve_api_key({"label": "m"}), "none")

    def test_resolve_all_keys_by_label(self):
        models = [
            {"label": "a", "api_key": "ka"},
            {"label": "b", "api_key_env": "SR_TEST_VAR"},
        ]
        with mock.patch.dict(os.environ, {"SR_TEST_VAR": "kb"}):
            self.assertEqual(resolve_api_keys(models), {"a": "ka", "b": "kb"})


class TestRunPackFailsFast(unittest.TestCase):
    """Bad credentials abort before httpx.Client is ever constructed."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "prompt.md").write_text("p", encoding="utf-8")
        (self.tmp / "extract.py").write_text(MINI_EXTRACT, encoding="utf-8")
        (self.tmp / "pack.yaml").write_text(MINI_PACK, encoding="utf-8")
        from sightread.pack import load_pack
        self.pack = load_pack(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_missing_key_raises_before_client(self):
        models = [{"label": "m1", "provider": "qwen", "api_key_env": "SR_MISSING_VAR"}]
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(runner.httpx, "Client",
                                  side_effect=AssertionError("client built")):
            with self.assertRaises(KeyError):
                runner.run_pack(self.pack, models, self.tmp / "out")
        self.assertFalse((self.tmp / "out" / "calls.jsonl").exists())

    def test_resolved_keys_never_hit_client_when_no_images(self):
        # Credentials resolve -> with zero images the loop is empty; Client
        # construction itself proves the resolve step passed cleanly.
        models = [{"label": "m1", "provider": "qwen", "api_key": "k"}]
        runner.run_pack(self.pack, models, self.tmp / "out")
        self.assertTrue((self.tmp / "out" / "calls.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
