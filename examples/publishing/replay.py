"""Read two public project formats locally, without executing their code.

With no arguments, use the included projections and historical assertions.
Use --annual-root or --arm-root for an isolated checkout with the same template.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import reckonlint as rl  # noqa: E402
from reckonlint.contract import digest, local_file, numeric, parse, require  # noqa: E402

ANNUAL = "bdd1cc0e133934d1ab02863e0604bf5d61a6dfbf"
ARM = "2d78e4909094addfc3a3c626ca0b8f03235d2564"
ONS = "https://www.ons.gov.uk/economy/grossdomesticproductgdp/bulletins/gdpmonthlyestimateuk/"
OGL = "Source: Office for National Statistics licensed under the Open Government Licence v.3.0."
MIT = "TurboVec ARM measurements © 2026 Ryan Codrai, MIT (LICENSE-TURBOVEC.txt)"
CAPTURE = "2026-12-22T07:06:45Z"


def source(rows, revision, credit, scope, basis, *, local=False):
    return dict(
        version=digest([rows, revision]),
        state="available",
        captured_at=CAPTURE,
        revision=revision,
        schema_id="projection/1",
        extractor={"id": "publishing-example", "version": "1"},
        rights={
            "reuse": "local" if local else "permitted",
            "basis": "Operator-approved local snapshot"
            if local
            else "See examples/publishing/README.md",
            "attribution": credit,
        },
        scope=scope,
        completeness="complete",
        evidence=basis,
        rows=rows,
    )


def plan(name, inputs, claims, after=None):
    return {
        "schema": "reckonlint/1",
        "project": name,
        "before": inputs,
        "after": inputs if after is None else after,
        "claims": claims,
    }


def run_check(p, *, full=False):
    with TemporaryDirectory() as w:
        r = rl.run(p, w, full=full)
        require(r["phase"] == "done" and r["current"], "check did not complete")
        require(
            rl.verify(w, r["job"], rebuild=True)["claims_compared"] == len(p["claims"]),
            "incomplete replay",
        )
        states = {v["id"]: v["state"] for v in rl.results(w, r["job"])}
        return dict(
            name=p["project"],
            checks=r["checked"],
            states=states,
            outputs=sorted({e["output"] for e in rl.impact(w, r["job"])}),
            unknown=r["unknown"],
            review=r["review"],
        )


def months():
    """Use disjoint series for month-on-month and rolling-quarter rates."""
    specs = [
        ("june", "2026-06", "july2026", "0.3", "august2026", "0.4", "one month", "3/10"),
        ("aug", "2026-08", "august2026", "0.1", "september2026", "0.0", "one month", "1/10"),
        ("rolling", "2026-08", "august2026", "0.7", "september2026", "0.6", "three months", "7/10"),
    ]
    before = {}
    after = {}
    claims = []
    for key, period, first, a, second, b, span, expected in specs:
        for target, slug, val in [(before, first, a), (after, second, b)]:
            scope = dict(
                unit="percent",
                region="UK",
                period=span + " ending " + period,
                definition="Real GDP growth against the preceding " + span,
                population="One headline estimate",
                grouping=span,
                exception="No growth is zero at displayed precision",
                footnote="One decimal place",
                exclusion="Annual comparisons excluded",
            )
            target[key] = source(
                [{"id": period, "value": val, "loc": "Sections 1 and 2"}],
                ONS + slug,
                OGL,
                scope,
                "One explicit published cell. See the linked bulletin.",
            )
            target[key]["captured_at"] = "2026-12-22T07:02:40Z"
        claims.append(
            dict(
                id=key,
                select=dict(source=key, ids=[period]),
                expected=expected,
                op="value",
                outputs=[key + "-paragraph"],
            )
        )
    return plan("ons-periods", before, claims, after)


def _annual_read(path):
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        require(next(reader, None) == ["date", "GDP"], "expected the annual ABMI columns")
        for i, row in enumerate(reader, 2):
            require(len(row) == 2 and re.fullmatch(r"[0-9]{4}-12-31", row[0]), "expected annual rows")
            require(
                re.fullmatch(r"[0-9]+", row[1]) and int(row[1]) > 0, "expected positive £ million"
            )
            rows.append({"id": row[0][:4], "value": row[1], "loc": f"data/data.csv#L{i}"})
    years = sorted(int(r["id"]) for r in rows)
    require(years and years == list(range(years[0], years[-1] + 1)), "incomplete or duplicate years")
    return rows


def _annual_article(root):
    if root is None:
        # Factual figures transcribed from the two leads and chart title.
        return {
            "README.md#L1": ("2.9", "2025", "6.3", "1948", "470"),
            "datapackage.json#/description": ("2.9", "2025", "6.3", "1948", "470"),
        }, ("1948", "2025")
    article = local_file(root, "README.md").read_text(encoding="utf-8")
    meta = parse(local_file(root, "datapackage.json").read_bytes())
    leads = {}
    for key, text in [
        ("README.md#L1", article.partition("\n")[0]),
        ("datapackage.json#/description", meta["description"]),
    ]:
        hit = re.match(
            r"UK real GDP was £([0-9]+\.[0-9]) trillion in ([0-9]{4}), ([0-9]+\.[0-9]) times its ([0-9]{4}) level of £([0-9]+) billion\.",
            text,
        )
        require(hit, "review annual lead template")
        leads[key] = hit.groups()
    span = re.findall(r"annual observations from ([0-9]{4}) to ([0-9]{4})\.", article)
    require(
        len(span) == 1
        and meta["views"][0]["title"]
        == "The UK economy is more than six times the size it was in 1948",
        "review years or chart template",
    )
    return leads, span[0]


def annual(root=None):
    rows = _annual_read(HERE / "annual.csv" if root is None else local_file(root, "data/data.csv"))
    leads, span = _annual_article(root)
    pop = f"Contiguous annual observations {min(r['id'] for r in rows)} through {max(r['id'] for r in rows)}"
    sc = dict(
        unit="GBP million",
        period="calendar year",
        region="UK",
        population=pop,
        definition="ABMI, seasonally adjusted chained volume series",
        footnote="One common vintage",
        grouping="One observation per calendar year",
        exception="December 31 represents the full year",
        exclusion="Quarterly observations excluded",
    )
    revision = (
        "https://github.com/datasets/gdp-uk/tree/" + ANNUAL
        if root is None
        else "local export " + digest(rows)
    )
    src = source(rows, revision, OGL, sc, pop, local=root is not None)
    years = [{**r, "value": r["id"]} for r in rows]
    year_src = source(
        years,
        revision,
        OGL,
        {**sc, "unit": "year", "definition": "Covered years"},
        pop,
        local=root is not None,
    )
    if root is not None:
        src["captured_at"] = year_src["captured_at"] = datetime.now(timezone.utc).isoformat()
    claims = []

    def select(year):
        return {"source": "gdp", "ids": [year]}

    def interval(name, output, year, center, step, den=None):
        # Positive conventional half-up rounding. Both edges matter.
        for edge, cmp, sign in [("low", ">=", -1), ("high", "<", 1)]:
            c = dict(
                id=name + "-" + edge,
                op="threshold",
                select=select(year),
                cmp=cmp,
                limit=str(center + sign * step / 2),
                expected=True,
                outputs=[output],
            )
            if den is not None:
                c["denominator"] = select(den)
            claims.append(c)

    for index, (output, (trillion, y, factor, base, billion)) in enumerate(leads.items()):
        prefix = f"lead{index}-"
        require(int(billion) % 10 == 0, "review rounding precision")
        interval(prefix + "recent", output, y, Decimal(trillion) * 1000000, Decimal(100000))
        interval(prefix + "start", output, base, Decimal(billion) * 1000, Decimal(10000))
        interval(prefix + "factor", output, y, Decimal(factor), Decimal("0.1"), base)
    for op, year in zip(("min", "max"), span, strict=True):
        claims.append(
            dict(id=op, op=op, select={"source": "years"}, expected=year, outputs=["README.md#data"])
        )
    # Interpret the chart headline as a statement about the last observation.
    claims.append(
        dict(
            id="title",
            op="threshold",
            select=select(max(r["id"] for r in rows)),
            denominator=select("1948"),
            cmp=">",
            limit="6",
            expected=True,
            outputs=["datapackage.json#/views/0/title"],
        )
    )
    return plan("gdp-uk", {"gdp": src, "years": year_src}, claims)


def _arm_data(root):
    expected = {
        f"speed_d{d}_{bits}bit_arm_{mode}.json": (d, bits, mode)
        for d, bits, mode in product((1536, 3072), (2, 4), ("mt", "st"))
    }
    if root is None:
        with (HERE / "timings.csv").open(encoding="utf-8") as f:
            entries = list(csv.DictReader(f))
        require(
            len(entries) == len(expected) and {e["file"] for e in entries} == set(expected),
            "check the benchmark projection",
        )
        return entries
    # This adapter knows just the eight cells and the cited template.
    folder = root / "benchmarks" / "results"
    require(not (root / "benchmarks").is_symlink() and not folder.is_symlink(), "unexpected link")
    require(
        {p.name for p in folder.glob("speed_d*_arm_*.json")} == set(expected), "review ARM cell set"
    )
    entries = []
    for name, (dim, bits, mode) in expected.items():
        d = parse(local_file(root, "benchmarks/results/" + name).read_bytes())
        require(
            (d["dim"], d["bit_width"], d["arch"], d["threading"]) == (dim, bits, "arm", mode),
            "ARM metadata changed",
        )
        entries.append({**d, "file": name})
    return entries


def _arm_article(path):
    out = {}
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if ("IndexPQFastScan by" in line and "on ARM" in line) or line.startswith(
            "On ARM, TurboQuant beats FAISS"
        ):
            bounds = re.findall(r" by ([0-9]+)–([0-9]+)%", line)
            require(len(bounds) == 1, "review range formatting")
            out[i] = bounds[0]
    require(len(out) == 2, "expected both ARM summaries")
    return out


def arm(root=None, *, old=False):
    if root is not None:
        require(not old, "use a checkout's own text")
        ranges = _arm_article(local_file(root, "README.md"))
    elif old:
        ranges = {19: ("10", "19"), 155: ("16", "24")}
    else:
        ranges = {19: ("19", "31"), 155: ("19", "31")}
    rows = []
    for pair in _arm_data(root):
        tq = numeric(pair["tq_ms_per_query"])
        faiss = numeric(pair["faiss_ms_per_query"])
        require(tq and faiss and tq > 0 and faiss > 0, "invalid timing")
        exact = (Fraction(faiss) / Fraction(tq) - 1) * 100
        # Rational nearest integer. Reject half-way values until an editor
        # explicitly decides how to treat a rounding tie.
        require(exact.denominator != 2, "rounding tie needs a policy")
        rows.append(
            {
                "id": pair["file"],
                "value": str(round(exact)),
                "loc": "benchmarks/results/" + pair["file"],
                "tq": str(pair["tq_ms_per_query"]),
                "faiss": str(pair["faiss_ms_per_query"]),
            }
        )
    sc = dict(
        unit="percent",
        period="one benchmark run",
        region="ARM only",
        population="2 dimensions x 2 bit widths x 2 threading modes",
        grouping="one per named JSON",
        definition="100 * (faiss_ms_per_query / tq_ms_per_query - 1)",
        footnote="nearest integer, exact ties need a policy",
        exception="no missing cells allowed",
        exclusion="x86, recall and insertion measurements excluded",
    )
    rev = (
        "https://github.com/RyanCodrai/turbovec/tree/" + ARM
        if root is None
        else "local export " + digest(rows)
    )
    s = source(
        rows, rev, MIT, sc, "All eight expected speed files checked by key.", local=root is not None
    )
    if root is not None:
        s["captured_at"] = datetime.now(timezone.utc).isoformat()
    claims = [
        dict(
            id=f"line{line}-{op}",
            op=op,
            select={"source": "speed"},
            expected=value,
            outputs=[f"README.md#L{line}"],
        )
        for line, ends in ranges.items()
        for op, value in zip(("min", "max"), ends, strict=True)
    ]
    return plan("arm-prior-text" if old else "arm", {"speed": s}, claims)


def replay():
    checks = []
    for p, want in [(months(), 3), (annual(), 0), (arm(old=True), 4), (arm(), 0)]:
        checked = run_check(p)
        require(checked["review"] == want and not checked["unknown"], "unexpected replay result")
        checks.append(checked)
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    paths = parser.add_mutually_exclusive_group()
    paths.add_argument("--annual-root", type=Path)
    paths.add_argument("--arm-root", type=Path)
    args = parser.parse_args()
    try:
        if not args.annual_root and not args.arm_root:
            print(json.dumps(replay(), indent=2))
            return 0
        result = run_check(annual(args.annual_root) if args.annual_root else arm(args.arm_root))
        print(json.dumps(result, sort_keys=True))
        return 2 if result["unknown"] else int(bool(result["review"]))
    except (KeyError, ValueError, TypeError, IndexError, OSError, OverflowError, csv.Error):
        print(
            '{"error":"inspect the expected file set, units and article template"}', file=sys.stderr
        )
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
