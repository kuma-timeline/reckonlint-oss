import unittest

from benchmarks.boundary import check


class Limits(unittest.TestCase):
    def test_typed_conclusions(self):
        cases = list(check())
        self.assertEqual(len(cases), 12)
        self.assertTrue(all(r["review_expected"] == r["review"] for r in cases))
        self.assertEqual(sum(r["review_expected"] and not r["fingerprint_changed"] for r in cases), 3)
        self.assertEqual(sum(not r["review_expected"] and r["fingerprint_changed"] for r in cases), 5)
