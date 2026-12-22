import unittest
from tempfile import TemporaryDirectory

from reckonlint import results, run, verify

from .cases import RESULT, SAME, SCOPE, UNKNOWN, pair, suite


class Semantics(unittest.TestCase):
    def test_regressions(self):
        for name, p, state, a, b in suite():
            with self.subTest(name=name), TemporaryDirectory() as w:
                s = run(p, w, batch=1)
                (x,) = results(w, s["job"])
                self.assertEqual(
                    (x["state"], x["before"]["value"], x["after"]["value"]), (state, a, b)
                )
                full = run(p, w, full=True)
                self.assertEqual([x], list(results(w, full["job"])))
                self.assertEqual(verify(w, s["job"], rebuild=True)["claims_compared"], 1)

    def test_scope_is_mandatory(self):
        p = pair([], [], "absent")
        p["after"]["s"]["scope"].pop("exclusion")
        with TemporaryDirectory() as w:
            s = run(p, w)
            self.assertEqual(s["states"], {UNKNOWN: 1})

    def test_changed_predicate(self):
        old = [{"id": "a", "region": "east", "value": "1"}]
        new = [{"id": "a", "region": "west", "value": "1"}]
        p = pair(old, new, "count", before={"index": ["region"]}, after={"index": ["region"]})
        p["claims"] = [
            dict(id=region, select={"source": "s", "where": {"region": region}}, op="count")
            for region in ("east", "west", "north")
        ]
        with TemporaryDirectory() as w:
            s = run(p, w)
            self.assertEqual(s["after_reused"], 1)
            self.assertEqual(s["states"], {RESULT: 2, SAME: 1})
            self.assertEqual(verify(w, s["job"], rebuild=True)["claims_compared"], 3)

    def test_scoped_duplicate_and_missing_field(self):
        old = [{"id": "a", "city": "甲", "value": "1"}]
        for extra, want in [
            ({"id": "b", "city": "乙"}, SAME),
            ({"id": "a", "city": "乙"}, UNKNOWN),
            ({"id": "b", "city": None}, UNKNOWN),
            ({"id": "b", "city": " "}, UNKNOWN),
        ]:
            with TemporaryDirectory() as w:
                p = pair(
                    old,
                    old + [extra],
                    "count",
                    before={"index": ["city"]},
                    after={"index": ["city"]},
                    rule={"select": {"source": "s", "where": {"city": "甲"}}},
                )
                s = run(p, w)
                self.assertEqual(s["states"], {want: 1}, extra)

    def test_composite_row_and_reorder_location(self):
        a = [
            {"company": "a", "year": "2024", "value": "8"},
            {"company": "a", "year": "2025", "value": "10", "footnote": "normal"},
        ]
        b = [dict(a[1], footnote="revised"), a[0]]
        cfg = {"key": ["company", "year"]}
        with TemporaryDirectory() as w:
            p = pair(a, b, before=cfg, after=cfg)
            rep = run(p, w)
            self.assertEqual(rep["states"], {SCOPE: 1})
            self.assertEqual(rep["changed_keys"], 1)
