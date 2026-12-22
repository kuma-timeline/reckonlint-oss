import unittest
from tempfile import TemporaryDirectory

import reckonlint as rl
from examples.emit import trial


class GeneratedRules(unittest.TestCase):
    def test_output_links(self):
        plan, counts = trial(205)
        with TemporaryDirectory() as w:
            rep = rl.run(plan, w)
            self.assertEqual(rep["review"], counts["expected_edits"])
            self.assertEqual(rep["after_reused"], 202)
            output = {x["output"] for x in rl.impact(w, rep["job"])}
            self.assertEqual(
                output, {"summary-0.md#total", "summary-100.md#total", "summary-200.md#total"}
            )
