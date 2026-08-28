import unittest

from sightread.cost import cost_of


class TestCost(unittest.TestCase):
    def test_local_free(self):
        self.assertEqual(cost_of("local", None, None, local=True),
                         {"usd": 0.0, "regime": "local-gpu"})

    def test_no_usage(self):
        self.assertEqual(cost_of("qwen", None, None), {"usd": None, "regime": "no-usage"})

    def test_deepseek_peak_vs_offpeak(self):
        usage = {"prompt_tokens": 1000, "completion_tokens": 10000}
        peak = cost_of("deepseek", usage, "2026-08-26T02:00:00Z")     # Wed 02:00 UTC
        off = cost_of("deepseek", usage, "2026-08-26T05:00:00Z")      # Wed 05:00 UTC
        self.assertEqual(peak["regime"], "peak")
        self.assertEqual(off["regime"], "off-peak")
        self.assertAlmostEqual(peak["usd"], off["usd"] * 2, places=3)

    def test_deepseek_cache_hit(self):
        usage = {"prompt_tokens": 1000, "prompt_cache_hit_tokens": 900,
                 "completion_tokens": 0}
        c = cost_of("deepseek", usage, "2026-08-26T02:00:00Z")
        self.assertAlmostEqual(c["usd"], (100 * 0.44 + 900 * 0.014) / 1e6, places=9)

    def test_glm_promo_window(self):
        usage = {"prompt_tokens": 1000, "completion_tokens": 1000}
        promo = cost_of("glm", usage, "2026-08-26T00:00:00+08:00")
        after = cost_of("glm", usage, "2026-09-15T00:00:00+08:00")
        self.assertEqual(promo["regime"], "promo")
        self.assertEqual(after["regime"], "list")
        self.assertAlmostEqual(promo["usd"] * 2, after["usd"], places=6)  # input doubles

    def test_qwen_cached(self):
        usage = {"prompt_tokens": 1000, "completion_tokens": 1000,
                 "prompt_tokens_details": {"cached_tokens": 400}}
        c = cost_of("qwen", usage, "2026-08-26T12:00:00Z")
        self.assertAlmostEqual(c["usd"], (600 * 0.50 + 400 * 0.10 + 1000 * 3.0) / 1e6, places=9)

    def test_unknown_provider_unpriced(self):
        self.assertIsNone(cost_of("newlab-xyz", {"prompt_tokens": 1, "completion_tokens": 1},
                                  "2026-08-26T12:00:00Z")["usd"])


if __name__ == "__main__":
    unittest.main()
