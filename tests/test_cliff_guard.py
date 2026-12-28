import unittest
from wayve.cliff_guard import evaluate_token_cliff_and_cache_slo

class CliffGuardTests(unittest.TestCase):
    def test_cliff_and_slo_flags(self):
        ok = evaluate_token_cliff_and_cache_slo(45_000, 0.93)
        self.assertFalse(ok["cliffTripped"])
        self.assertFalse(ok["cacheSloBreached"])
        bad = evaluate_token_cliff_and_cache_slo(95_000, 0.62)
        self.assertTrue(bad["cliffTripped"])
        self.assertTrue(bad["cacheSloBreached"])
        self.assertEqual(len(bad["actions"]), 2)
