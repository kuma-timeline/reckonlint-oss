"""Constructed examples test accounting only. No experimental observations here."""

import json
import unittest
from copy import deepcopy

from benchmarks.field_trial import score


def exercise():
    labels = {
        "A": {"critical": True, "action": "review"},
        "B": {"critical": False, "action": "unknown"},
    }
    a = {
        "setup_ms": 0,
        "review_ms": 2,
        "opened_sources": 1,
        "input_tokens": None,
        "tool_calls": 0,
        "decisions": {
            "A": {"action": "review", "support_ok": True, "condition_ok": False},
            "B": {"action": "unchanged", "support_ok": False, "condition_ok": None},
        },
    }
    b = deepcopy(a)
    b["setup_ms"] = 3
    b["decisions"]["B"].update(action="unknown", support_ok=True)
    return dict(pair="test", gold=labels, baseline=a, assisted=b)


class FieldTrial(unittest.TestCase):
    def test_no_hiding_unsupported_or_unmeasured_answers(self):
        x = exercise()
        y = deepcopy(x)
        y["pair"] = "second"
        for arm in ("assisted", "baseline"):
            y[arm]["input_tokens"] = 10
        r = score(map(json.dumps, [x, y]))
        self.assertEqual((r["pairs"], r["decisions"], r["critical_conditions"]), (2, 4, 2))
        self.assertEqual(r["assisted"]["correct_action"], 4)
        self.assertEqual(r["assisted"]["fully_supported"], 2)
        self.assertEqual(r["baseline"]["false_clean"], 2)
        self.assertEqual(r["assisted"]["elapsed_ms"], 10)
        self.assertIsNone(r["assisted"]["input_tokens"])
        self.assertEqual(r["input_tokens_pairs"], 1)

    def test_missing_unpaired_and_duplicate_data_rejected(self):
        x = exercise()
        for invalid in ([], [json.dumps(x)] * 2, ['{"pair":"x","pair":"y"}'], [""]):
            with self.assertRaises(ValueError):
                score(invalid)
        for broken in ("decisions", "input_tokens", "review_ms"):
            x = exercise()
            x["baseline"][broken] = {"decisions": {}, "input_tokens": 55, "review_ms": False}[broken]
            with self.assertRaises(ValueError):
                score([json.dumps(x)])
