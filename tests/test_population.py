"""Real numeric example with independent enumeration and a pinned projection."""

import csv
import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import reckonlint as rl

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "cldr"


class Entries(unittest.TestCase):
    def test_territory_crossings(self):
        expected = {
            "45": "4c759392eb76e9bf8fd649aa1c4f66c4af8cceb02b0c63b0426ce9497a09cd04",
            "47": "e44e921ece184e3dd74b4ae3f205b35e7b1082534d035f0e49f57425945996c2",
        }
        editions = []
        for tag, sha in expected.items():
            file = EXAMPLE / f"population-{tag}.csv"
            self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(), sha)
            with file.open(encoding="utf8") as f:
                rows = {r["id"]: int(r["value"]) for r in csv.DictReader(f)}
            self.assertEqual(len(rows), 258)
            editions.append(rows)
        a, b = editions
        self.assertEqual(a.keys(), b.keys())
        self.assertEqual(sum(a[k] != b[k] for k in a), 229)
        self.assertEqual({k for k in a if a[k] < a["RE"] and b[k] > b["RE"]}, {"GY", "BT"})
        with TemporaryDirectory() as w:
            r = rl.run(EXAMPLE / "population.json", w)
            self.assertEqual(r["states"], {"unchanged": 4, "result_changed": 4})
            data = {v["id"]: v for v in rl.results(w, r["job"])}
            checks = {}
            for side, obs in zip(("before", "after"), editions, strict=True):

                def check(k, v, side=side):
                    self.assertEqual(data[k][side]["value"], v)
                    checks[k, side] = v

                for code in ["RE", "EH", "JP"]:
                    vals = sorted(obs.values(), reverse=True)
                    check(
                        "position-" + code,
                        {"rank": vals.index(obs[code]) + 1, "ties": vals.count(obs[code])},
                    )
                    check("reported-" + code, str(obs[code]))
                check("limit-JP", obs["JP"] >= 124000000)
                check("codes", str(len(obs)))
            self.assertEqual(len(checks), 16)
            items = rl.packet(w, r["job"], budget=65536)["items"]
            item = next(i for i in items if i["id"] == "position-RE")
            self.assertEqual([x["key"] for x in item["example_changes"]], ["BT", "GY"])
            self.assertTrue(
                all(x["vs_target"] == ["below", "above"] for x in item["example_changes"])
            )
            from reckonlint.screen import render

            report = Path(w) / "rank.html"
            render(w, r["job"], report, lang="ja")
            html = report.read_text(encoding="utf-8")
            self.assertLess(html.index("position-RE"), html.index("position-EH"))
            self.assertIn("BT、GYがREを上回りました。", html)
            self.assertIn("787,584", html)
            self.assertEqual(rl.verify(w, r["job"], rebuild=True)["claims_compared"], 8)
