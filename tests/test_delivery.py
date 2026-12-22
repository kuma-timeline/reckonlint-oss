"""Receipt semantics, untrusted data, small budgets and revocation."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import reckonlint as rl
from reckonlint.contract import dump

from .cases import pair, rows, table


class Delivery(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = Path(tmp.name)

    def test_whole_units_budgets_and_ack(self):
        p = pair(rows(("甲", 12)), rows(("甲", 22)))
        p["claims"] = [
            dict(p["claims"][0], id=f"claim{i:04}", title="日本語「変化」") for i in range(121)
        ]
        job = rl.run(p, self.w)["job"]
        small = rl.packet(self.w, job, budget=500)
        self.assertTrue(small["blocked"])
        self.assertEqual(small["remaining"], 121)
        step = small["required"]
        a = rl.packet(self.w, job, budget=step)
        self.assertEqual(len((dump(a) + "\n").encode()), step)
        self.assertEqual(len(a["items"]), 1)
        self.assertEqual(a, rl.packet(self.w, job, budget=step))
        self.assertFalse(rl.acknowledge(self.w, job, a["receipt"])["replay"])
        self.assertTrue(rl.acknowledge(self.w, job, a["receipt"])["replay"])
        with self.assertRaises(rl.Problem):
            rl.acknowledge(self.w, job, "0" * 64)
        rest = rl.packet(self.w, job, budget=2**24)
        self.assertEqual(len(rest["items"]), 120)
        self.assertEqual(len({r["id"] for r in a["items"] + rest["items"]}), 121)
        self.assertEqual(rest["remaining"], 0)
        self.assertEqual(rl.status(self.w, job)["pending"], 120)
        rl.acknowledge(self.w, job, rest["receipt"])
        self.assertEqual(rl.packet(self.w, job)["items"], [])
        self.assertEqual(rl.status(self.w, job)["pending"], 0)
        self.assertEqual(len(list(rl.results(self.w, job))), 121)

    def test_custom_meter_and_unacknowledged_revision(self):
        p = pair(rows(("一", 1)), rows(("一", 2)))
        a = rl.run(p, self.w)
        kw = dict(meter=len, unit_name="code points")
        pkt = rl.packet(self.w, a["job"], **kw)
        budget = len(dump(pkt)) + 1
        self.assertEqual(pkt, rl.packet(self.w, a["job"], budget=budget, **kw))
        self.assertTrue(rl.packet(self.w, a["job"], budget=budget - 1, **kw)["blocked"])
        with self.assertRaises(rl.Problem):
            rl.packet(self.w, a["job"], meter=lambda s: -1, unit_name="x")
        p["before"]["s"] = p["after"]["s"]
        p["after"]["s"] = table(rows(("一", 2)), "3")
        current = rl.run(p, self.w)
        self.assertEqual(current["review"], 0)
        self.assertEqual(current["pending"], 1)
        item = rl.packet(self.w, current["job"])["items"][0]
        self.assertEqual(item["unacknowledged_since"], a["job"])
        with self.assertRaises(rl.Problem):
            rl.acknowledge(self.w, a["job"], pkt["receipt"])
        with self.assertRaises(rl.Problem):
            rl.packet(self.w, a["job"])

    def test_abandoned_refresh_does_not_hide_pending_review(self):
        p = pair(rows(("A", 1)), rows(("A", 2)))
        a = rl.run(p, self.w)
        self.assertEqual(a["pending"], 1)
        abandoned = []
        for version in ("3", "4", "5"):
            p["before"]["s"] = p["after"]["s"]
            p["after"]["s"] = table(rows(("A", 2)), version)
            b = rl.run(p, self.w, batches=0)
            self.assertNotEqual(b["phase"], "done")
            abandoned.append(b["job"])
        p["before"]["s"] = p["after"]["s"]
        p["after"]["s"] = table(rows(("A", 2)), "6")
        final = rl.run(p, self.w)
        self.assertEqual((final["review"], final["pending"]), (0, 1))
        (item,) = rl.packet(self.w, final["job"])["items"]
        self.assertEqual(item["unacknowledged_since"], a["job"])
        self.assertFalse(rl.resume(self.w, abandoned[-1])["current"])
        self.assertEqual(rl.packet(self.w, final["job"])["items"], [item])

    def test_semantic_dedup_then_correction(self):
        p = pair(rows(("A", 3)), rows(("A", 4)))
        a = rl.run(p, self.w)
        r = rl.packet(self.w, a["job"])
        rl.acknowledge(self.w, a["job"], r["receipt"])
        p["before"]["s"] = p["after"]["s"]
        p["after"]["s"] = table(rows(("A", 4)), "3")
        b = rl.run(p, self.w)
        self.assertEqual(rl.packet(self.w, b["job"], include_all=True)["items"], [])
        p["before"]["s"] = p["after"]["s"]
        p["after"]["s"] = table(rows(("A", 3)), "4")
        c = rl.run(p, self.w)
        self.assertEqual(rl.packet(self.w, c["job"])["items"][0]["now"], "3")
        rl.review(self.w, c["job"], "sample", "defer", "Need evidence.")
        rl.review(self.w, c["job"], "sample", "confirmed", "Verified from original.")
        self.assertEqual(
            [x["decision"] for x in rl.reviews(self.w, c["job"])], ["defer", "confirmed"]
        )
        self.assertEqual(rl.status(self.w, c["job"])["review"], 1)

    def test_reversal_before_receipt_must_be_visible(self):
        p = pair(rows(("A", 1)), rows(("A", 2)))
        a = rl.run(p, self.w)
        receipt = rl.packet(self.w, a["job"])["receipt"]
        rl.acknowledge(self.w, a["job"], receipt)
        p["before"]["s"] = p["after"]["s"]
        p["after"]["s"] = table(rows(("A", 3)), "3")
        b = rl.run(p, self.w)
        self.assertEqual(b["pending"], 1)
        p["before"]["s"] = p["after"]["s"]
        p["after"]["s"] = table(rows(("A", 2)), "4")
        c = rl.run(p, self.w)
        self.assertEqual(c["pending"], 1)
        pkt = rl.packet(self.w, c["job"])
        (item,) = pkt["items"]
        self.assertEqual((item["was"], item["now"]), ("3", "2"))
        self.assertEqual(item["unacknowledged_since"], b["job"])
        rl.acknowledge(self.w, c["job"], pkt["receipt"])
        replay = rl.run(p, self.w, full=True)
        self.assertEqual(replay["pending"], 0)

    def test_new_historical_problem_with_same_current_value(self):
        p = pair(rows(("A", 1)), rows(("A", 2)))
        a = rl.run(p, self.w)
        rl.acknowledge(self.w, a["job"], rl.packet(self.w, a["job"])["receipt"])
        p["before"]["s"] = table(rows(("A", 2)), "3", completeness="unknown")
        p["after"]["s"] = table(rows(("A", 2)), "4")
        b = rl.run(p, self.w)
        self.assertEqual(b["pending"], 1)
        packet = rl.packet(self.w, b["job"])
        (item,) = packet["items"]
        self.assertFalse(item["usable"])
        self.assertNotIn("now", item)
        self.assertEqual(item["state"], "incomplete_or_unknown")
        rl.acknowledge(self.w, b["job"], packet["receipt"])
        p["before"]["s"] = table(rows(("A", 2)), "5")
        p["before"]["s"]["scope"]["exception"] = "earlier carve-out"
        c = rl.run(p, self.w)
        self.assertEqual(c["pending"], 1)
        new = rl.packet(self.w, c["job"])["items"][0]
        self.assertEqual(new["state"], "scope_or_definition_changed")
        self.assertEqual(new["sources"]["s"]["old_scope"]["exception"], "earlier carve-out")

    def test_bad_refresh_and_revocation_are_sticky(self):
        p = pair(rows(("x", 1)), rows(("x", 4)))
        old = rl.run(p, self.w)
        p["after"]["s"] = table(rows(("x", 22)), "3", sha256="0" * 64)
        with self.assertRaises(rl.Problem):
            rl.run(p, self.w)
        with self.assertRaises(rl.Problem):
            rl.packet(self.w, old["job"])
        p["after"]["s"] = table([], "4", state="withdrawn")
        p["claims"][0]["title"] = "PRIVATE-TITLE"
        revoked = rl.run(p, self.w)
        item = rl.packet(self.w, revoked["job"])["items"][0]
        self.assertEqual(item["withdrawn"], ["s"])
        self.assertFalse(item["usable"])
        self.assertNotIn("PRIVATE-TITLE", dump(item))
        self.assertNotIn("was", item)
        p["after"]["s"] = table(rows(("x", 4)), "5")
        with self.assertRaises(rl.Problem):
            rl.run(p, self.w)
        self.assertTrue(list(rl.trace(self.w, old["job"], "sample")))

    def test_withheld_sources_cannot_be_quoted(self):
        p = pair(rows(("word", "sensitive")), rows(("word", "do not deliver")), "text")
        p["before"]["s"]["rights"] = {"basis": "local contract", "reuse": "local"}
        r = rl.run(p, self.w)
        pkt = rl.packet(self.w, r["job"])
        self.assertEqual(pkt["items"][0]["withheld"], "local_trace_only")
        self.assertNotIn('deliver"', dump(pkt))
        self.assertNotIn("sensitive", dump(pkt))
