"""Check the external examples against independent calculations and adverse edits."""

import copy
import csv
import unittest
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

import reckonlint as rl
from examples.publishing import replay


class Publications(unittest.TestCase):
    def test_replay_expected_outputs_and_periods(self):
        periods, annual, old, new = replay.replay()
        self.assertEqual(
            set(periods["outputs"]), {"june-paragraph", "aug-paragraph", "rolling-paragraph"}
        )
        self.assertEqual(set(old["outputs"]), {"README.md#L19", "README.md#L155"})
        self.assertEqual((old["review"], new["review"], annual["review"]), (4, 0, 0))
        with TemporaryDirectory() as w:
            r = rl.run(replay.months(), w)
            self.assertEqual(
                {
                    x["id"]: (x["before"]["value"], x["after"]["value"])
                    for x in rl.results(w, r["job"])
                },
                {"june": ("3/10", "2/5"), "aug": ("1/10", "0"), "rolling": ("7/10", "3/5")},
            )

    def test_annual_arithmetic_and_two_publishing_surfaces(self):
        p = replay.annual()
        data = {r["id"]: int(r["value"]) for r in p["after"]["gdp"]["rows"]}
        self.assertEqual(sorted(map(int, data)), list(range(1948, 2026)))
        self.assertEqual((data["1948"], data["2025"]), (468350, 2940195))
        self.assertEqual(round(data["2025"] / data["1948"], 1), 6.3)
        self.assertEqual(round(data["2025"] / 1e6, 1), 2.9)
        self.assertEqual(round(data["1948"] / 1e3, -1), 470)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root / "test.csv"
            f.write_text("date,GDP\n2023-12-31,8\n2025-12-31,9\n", encoding="utf8")
            with self.assertRaises(rl.Problem):
                replay._annual_read(f)
        for value, n in [("2949999", 0), ("2950000", 2)]:
            # One artificial correction changes the £ trillion statement
            # in both leads, while the other assertions still hold.
            q = copy.deepcopy(p)
            for row in q["after"]["gdp"]["rows"]:
                if row["id"] == "2025":
                    row["value"] = value
            checked = replay.run_check(q)
            self.assertEqual(checked["review"], n)
            self.assertEqual(len(checked["outputs"]), n)

    def test_aggregate_from_independent_decimal_arithmetic(self):
        with (replay.HERE / "timings.csv").open(encoding="utf8") as f:
            data = list(csv.DictReader(f))
        self.assertEqual(len(data), 8)
        raw = [
            (Decimal(row["faiss_ms_per_query"]) / Decimal(row["tq_ms_per_query"]) - 1) * 100
            for row in data
        ]
        self.assertEqual(
            tuple(round(x, 3) for x in (min(raw), max(raw))), (Decimal("19.417"), Decimal("31.059"))
        )
        rounded = [x.quantize(Decimal("1"), rounding=ROUND_HALF_UP) for x in raw]
        self.assertEqual((min(rounded), max(rounded)), (19, 31))
        self.assertEqual([int(r["value"]) for r in replay.arm()["after"]["speed"]["rows"]], rounded)

    def test_bad_templates_do_not_pass_silently(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "README.md"
            path.write_text("Unrecognized headline", encoding="utf8")
            with self.assertRaises(rl.Problem):
                replay._arm_article(path)
            with self.assertRaises(rl.Problem):
                replay._arm_data(Path(d))
