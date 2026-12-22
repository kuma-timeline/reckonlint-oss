"""Check incomplete evidence, remapping, input ambiguity and local safety."""

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import reckonlint as rl
from reckonlint.contract import dump, parse
from reckonlint.screen import render

from .cases import SAME, SCOPE, UNKNOWN, pair, rows
from .test_recovery import as_file


class Edges(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)
        self.w = self.p / "w"

    def test_unknown_is_not_zero(self):
        for i, s in enumerate(
            ["", None, "1,000", "-", "1e1000000000", "1e-99999999999", "NaN", " 11", "−4", "1" * 1500]
        ):
            x = pair(rows(("a", 1)), [{"id": "a", "value": s}])
            self.assertEqual(rl.run(x, self.p / str(i))["states"], {UNKNOWN: 1})
        for i, bad in enumerate(
            [
                {"state": "partial"},
                {"completeness": "partial"},
                {"scope": {}},
                {"state": "superseded"},
            ]
        ):
            x = pair([], [], "absent", after=bad)
            rep = rl.run(x, self.p / ("m" + str(i)))
            (row,) = rl.results(self.p / ("m" + str(i)), rep["job"])
            self.assertIsNone(row["after"]["value"])
            self.assertTrue(row["requires_review"])

    def test_change_of_formula_alone(self):
        raw = rows(("a", 1), ("b", 4), ("c", 4))
        q = {"source": "s"}
        p = pair(
            raw,
            raw,
            "rank",
            rule=dict(
                target="a",
                ties="dense",
                previous=dict(op="rank", select=q, target="a", ties="competition"),
            ),
        )
        s = rl.run(p, self.w)
        (row,) = rl.results(self.w, s["job"])
        self.assertEqual(row["state"], SCOPE)
        self.assertEqual([row[k]["value"]["rank"] for k in ("before", "after")], [3, 2])
        self.assertIn("calculation:rule", row["reasons"])
        self.assertEqual(s["changed_keys"], 0)
        self.assertEqual(s["after_reused"], 0)
        self.assertEqual(len(list(rl.impact(self.w, s["job"]))), 1)
        self.assertEqual(rl.verify(self.w, s["job"], rebuild=True)["claims_compared"], 1)
        p["claims"][0]["previous"].update(op="sum")
        with self.assertRaises(rl.Problem):
            rl.validate(p)

    def test_previous_filters_and_location(self):
        a = [dict(id="a", year="23", value="101"), dict(id="b", year="24", value="100")]
        b = [dict(id="a", year="23", value="11"), dict(id="b", year="24", value="121")]
        p = pair(
            a,
            b,
            "sum",
            rule=dict(
                select={"source": "s", "where": {"year": "24"}},
                previous=dict(op="sum", select={"source": "s", "where": {"year": "23"}}),
            ),
        )
        job = rl.run(p, self.w)["job"]
        rows_seen = [x["key"] for x in rl.trace(self.w, job, "sample") if x["kind"] == "record"]
        self.assertEqual(rows_seen, ["a", "b"])
        changes = [x for x in rl.trace(self.w, job, "sample", changes=True) if "key" in x]
        self.assertEqual(
            [(x["before"]["in_scope"], x["after"]["in_scope"]) for x in changes],
            [(True, False), (False, True)],
        )

    def test_membership_and_footnote_simultaneously(self):
        p = pair(
            [dict(id="a", value="8", footnote="old")],
            [dict(id="a", value="8", footnote="new"), dict(id="b", value="2")],
        )
        (row,) = rl.results(self.w, rl.run(p, self.w)["job"])
        self.assertEqual(row["state"], SCOPE)
        self.assertTrue(
            {"main:members", "main:conditions", "calculation:result"} <= set(row["reasons"])
        )

    def test_numerical_cancellation_is_still_explained(self):
        a = rows(("a", 4), ("b", 6))
        b = rows(("a", 5), ("b", 5))
        r = rl.run(pair(a, b), self.w)
        (x,) = rl.results(self.w, r["job"])
        self.assertEqual(x["state"], SAME)
        self.assertEqual(x["reasons"], ["main:inputs"])
        self.assertFalse(list(rl.impact(self.w, r["job"])))
        self.assertEqual(
            [item["kind"] for item in rl.deltas(self.w, r["job"])], ["edition", "edited", "edited"]
        )

    def test_exact_integer_and_decimal_fold(self):
        for i, (op, terms, answer) in enumerate(
            (
                ("mean", ("000001", "9", "006"), "16/3"),
                ("mean", ("1", "2.5", "-3e-1"), "16/15"),
                ("sum", ("9999999999999999999999", "0.2", "-9999999999999999999999"), "1/5"),
                ("min", ("2", "1.3", "007"), "13/10"),
                ("max", ("2", "1.3", "007"), "7"),
                ("max", ("2", "１２", "007"), None),
            )
        ):
            raw = rows(*[(str(j), n) for j, n in enumerate(terms)])
            p = pair(raw, raw, op)
            w = self.p / f"n{i}"
            (result,) = rl.results(w, rl.run(p, w)["job"])
            self.assertEqual(result["after"]["value"], answer)
            self.assertEqual(result["state"], UNKNOWN if answer is None else SAME)
        raw = rows(("x", "1"), ("y", "7"))
        p = pair(
            raw,
            raw,
            "ratio",
            rule=dict(
                select={"source": "s", "ids": ["x"]}, denominator={"source": "s", "ids": ["y"]}
            ),
        )
        (result,) = rl.results(self.w, rl.run(p, self.w)["job"])
        self.assertEqual(result["after"]["value"], "1/7")

    def test_bounded_unit_retry(self):
        for name, content, fmt in [
            ("csv", 'id,value,other\na,3,ok\nb,4,"' + ("a" * 24) + "\n" + ("x" * 25) + '"\n', "csv"),
            (
                "jsonl",
                '{"id":"a","value":"3"}\n{"id":"b","value":"4","memo":"' + "い" * 200 + '"}\n',
                "jsonl",
            ),
            ("json", json.dumps(rows(("a", 3), ("b", 4))), "json"),
            ("bundles", dump(dict(doc="D", blocks=rows(("a", 3), ("b", 4)))) + "\n", "bundles"),
        ]:
            (self.p / name).write_bytes(content.encode())
            p = pair([], [])
            for side in ("before", "after"):
                as_file(p[side]["s"], name, fmt)
            w = self.p / (name + "-work")
            r = rl.run(p, w, root=self.p, batch=1, unit_bytes=40)
            self.assertEqual(r["phase"], "import")
            self.assertIn("--unit-bytes", r["paused"])
            rep = rl.resume(w, r["job"], unit_bytes=2000, batch=1)
            self.assertEqual(rep["states"], {SAME: 1})
            (row,) = rl.results(w, r["job"])
            self.assertEqual(row["after"]["value"], "7")
            self.assertEqual(rep["inputs"]["after/s"]["records"], 2)

    def test_missing_and_ambiguous_input(self):
        for i, (data, fmt) in enumerate(
            [
                ("a,a\nx,y\n", "csv"),
                ("id,value\na\n", "csv"),
                ('id,value\na,"3', "csv"),
                ('[{"id":"z","id":"z"}]', "json"),
                ('{"id":"z","value":true}', "jsonl"),
                ('{"id":"z","value":NaN}', "jsonl"),
                ('{"value":"1"}', "jsonl"),
                ('{"id":"x","_delete":true}', "jsonl"),
                ('{"id":"x","value":{}}', "jsonl"),
            ]
        ):
            (self.p / "file").write_text(data)
            p = pair([], [])
            as_file(p["before"]["s"], "file", fmt)
            with self.subTest(fmt=fmt, i=i), self.assertRaises((ValueError, __import__("csv").Error)):
                rl.run(p, self.p / ("x" + str(i)), root=self.p)
        for inp in ('{"a":1,"a":2}', '{"x":Infinity}'):
            with self.assertRaises(rl.Problem):
                parse(inp)
        for args in (
            {"seconds": float("nan")},
            {"reserve": -1},
            {"unit_bytes": 0},
            {"batch": False},
            {"batches": -1},
        ):
            with self.assertRaises(rl.Problem):
                rl.run(pair([], [], "count"), self.w, **args)

    def test_symlinks_and_url_credentials(self):
        (self.p / "private").write_bytes(b"private")
        sub = self.p / "inputs"
        sub.mkdir()
        forbidden = ["../private", str(self.p / "private")]
        if os.name == "posix":
            (sub / "alias").symlink_to(self.p / "private")
            forbidden.append("alias")
        for i, f in enumerate(forbidden):
            p = pair([], [])
            as_file(p["before"]["s"], f, "csv")
            with self.assertRaises(rl.Problem):
                rl.run(p, self.p / ("w" + str(i)), root=sub)
        for url in (
            "https://user:pass@example.org",
            "http://example.org",
            "https://example.org?token=secret",
            "file:///tmp/other",
        ):
            with self.assertRaises(rl.Problem):
                rl.validate(pair([], [], after={"url": url}))

    def test_html_is_escaped_paginated_private_and_no_overwrite(self):
        bad = '</summary><script>alert("payload")</script><img src="//example.invalid" onerror="x">'
        p = pair(rows(("a", "safe")), rows(("a", bad)), "text", rule={"title": bad, "outputs": [bad]})
        p["claims"] = [dict(p["claims"][0], id=f"c{i:02}") for i in range(9)]
        rep = rl.run(p, self.w)
        path = self.p / "report #1.html"
        self.assertEqual(render(self.w, rep["job"], path, page_size=4), 3)
        with self.assertRaises(rl.Problem):
            render(self.w, rep["job"], path, page_size=4)
        files = sorted(self.p.glob("*.html"))
        self.assertEqual(len(files), 3)
        for f in files:
            text = f.read_text()
            self.assertNotIn("<script", text)
            self.assertIn("&lt;script", text)
            self.assertIn("default-src 'none'", text)
            self.assertIn("report%20%231", text)
            if os.name == "posix":
                self.assertEqual(f.stat().st_mode & 0o077, 0)

    def test_no_auxiliary_columns_in_delivery(self):
        p = pair(
            [dict(id="a", value="1", memo="auxiliary-old")],
            [dict(id="a", value="2", memo="auxiliary-new")],
        )
        rep = rl.run(p, self.w)
        pkt = rl.packet(self.w, rep["job"])
        self.assertNotIn("auxiliary", dump(pkt))
        self.assertEqual(
            pkt["items"][0]["proof"]["groups"]["main"]["witnesses"][0]["other_fields"], 1
        )
        self.assertIn("auxiliary-old", dump(list(rl.trace(self.w, rep["job"], "sample"))))
