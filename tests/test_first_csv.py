"""Cross-row dependencies in an editable, entirely fictional CSV report."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import reckonlint as rl

FIXTURE = Path(__file__).resolve().parents[1] / "examples/first-csv"


class FirstCsv(unittest.TestCase):
    def test_only_the_note_changes_both_dependent_claims(self):
        with TemporaryDirectory() as w:
            result = rl.run(FIXTURE / "plan.json", w)
            job = result["job"]
            rows = {row["id"]: row for row in rl.results(w, job)}
            self.assertEqual((result["changed_keys"], result["review"], result["unknown"]), (1, 2, 0))
            self.assertEqual(
                {row["output"] for row in rl.impact(w, job)},
                {"release.md#cutoff", "release.md#leader", "card.md#comparison"},
            )
            for rule in ("cutoff", "leader"):
                self.assertEqual(rows[rule]["state"], "scope_or_definition_changed")
            for rule in ("literal", "control"):
                self.assertEqual(rows[rule]["state"], "unchanged")
            self.assertTrue(all(r["before"]["value"] == r["after"]["value"] for r in rows.values()))
            patch = [c for c in rl.trace(w, job, "cutoff", changes=True) if "key" in c]
            self.assertEqual([c["key"] for c in patch], ["protocol-A"])
            self.assertIn("仅首次", patch[0]["before"]["row"]["value"])
            self.assertIn("3回の最高点", patch[0]["after"]["row"]["value"])
            self.assertEqual(rl.verify(w, job, rebuild=True)["claims_compared"], 4)

    def test_missing_note_blocks_dependent_conclusions(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            (root / "old.csv").write_bytes((FIXTURE / "old.csv").read_bytes())
            raw = (FIXTURE / "new.csv").read_bytes().splitlines(keepends=True)
            (root / "new.csv").write_bytes(
                b"".join(r for r in raw if not r.startswith(b"protocol-A,"))
            )
            plan = json.loads((FIXTURE / "plan.json").read_bytes())
            out = rl.run(plan, root / "work", root=root)
            self.assertEqual(out["states"], {"unchanged": 2, "incomplete_or_unknown": 2})
            self.assertEqual(
                {x["id"] for x in rl.results(root / "work", out["job"], changes=True)},
                {"leader", "cutoff"},
            )
