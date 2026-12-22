"""Hand-selected limits of binary change notifications. This set is deliberately adversarial."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from reckonlint import results, run
from reckonlint.contract import digest, dump
from tests.cases import HOLD, RESULT, SAME, SCOPE, SET, UNKNOWN, pair, rows, table


def examples():
    def two(a, b):
        return rows(("a", a), ("b", b))

    base = two(10, 2)
    yield "offsetting edits", pair(two(4, 6), two(5, 5)), SAME
    yield (
        "unchanged share",
        pair(
            two(1, 10),
            two(2, 20),
            "ratio",
            rule=dict(
                select={"source": "s", "ids": ["a"]}, denominator={"source": "s", "ids": ["b"]}
            ),
        ),
        SAME,
    )
    yield "above cutoff", pair(base, two(11, 2), "threshold", rule=dict(cmp=">=", limit="8")), SAME
    yield (
        "runner-up corrected",
        pair(base, two(10, 5), "rank", rule=dict(ties="competition", target="a")),
        SAME,
    )
    yield "count excludes amounts", pair(base, two(10, 5), "count"), SAME
    yield "same total, substituted member", pair(base, rows(("a", 10), ("c", 2))), SET
    yield (
        "tied leader",
        pair(base, two(10, 10), "rank", rule=dict(ties="competition", target="a")),
        RESULT,
    )
    yield "underlying numeric error", pair(two(1, "bad"), two(1, "bad")), UNKNOWN
    yield "initial assertion unsupported", pair(base, base, rule=dict(expected="13")), HOLD
    yield (
        "both sides partial",
        pair([], [], "absent", before={"state": "partial"}, after={"state": "partial"}),
        UNKNOWN,
    )
    yield (
        "amended cutoff, same answer",
        pair(
            base,
            base,
            "threshold",
            rule=dict(
                cmp=">=",
                limit="9",
                previous=dict(op="threshold", select={"source": "s"}, cmp=">=", limit="8"),
            ),
        ),
        SCOPE,
    )
    rule = {"requires": [{"source": "note", "ids": ["n"]}]}
    p = pair(base, base, rule=rule)
    p["before"]["note"] = table(rows(("n", "import only")))
    p["after"]["note"] = table(rows(("n", "includes assembly")), "2")
    yield "external note", p, SCOPE


def fingerprint(plan, side):
    claim = plan["claims"][0]
    rule = {k: v for k, v in claim.items() if k not in ("previous", "outputs", "title", "id")}
    if side == "before" and "previous" in claim:
        rule = claim["previous"]
    sels = [rule["select"], *rule.get("requires", [])]
    if "denominator" in rule:
        sels.append(rule["denominator"])
    evidence = []
    for sel in sels:
        source = plan[side][sel["source"]]
        rows = sorted(
            dump(r)
            for r in source["rows"]
            if ("ids" not in sel or r["id"] in sel["ids"])
            and all(r.get(k) == v for k, v in sel.get("where", {}).items())
        )
        evidence.append(
            [
                source["state"],
                source["scope"],
                source["completeness"],
                bool(source.get("evidence")),
                rows,
            ]
        )
    return digest([evidence, rule])


def check():
    for label, p, state in examples():
        with TemporaryDirectory() as w:
            rep = run(p, w)
            (one,) = results(w, rep["job"])
            (rebuilt,) = results(w, run(p, w, full=True)["job"])
            if one != rebuilt or one["state"] != state:
                raise ValueError(label)
            yield {
                "label": label,
                "fingerprint_changed": fingerprint(p, "before") != fingerprint(p, "after"),
                "review_expected": state != SAME,
                "state": one["state"],
                "review": one["requires_review"],
            }


if __name__ == "__main__":
    for data in check():
        print(json.dumps(data, sort_keys=True))
