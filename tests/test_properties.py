"""Seeded differential checks. The reference below imports no evaluator or selector code."""

from __future__ import annotations

import hashlib
import json
import random
import unittest
from fractions import Fraction
from tempfile import TemporaryDirectory

from reckonlint import results, run

from .cases import RESULT, SAME, SET, UNKNOWN, pair


def reference(rows, c):
    def choose(sel):
        return {
            x["id"]: Fraction(x["value"])
            for x in rows
            if ("ids" not in sel or x["id"] in sel["ids"])
            and all(x.get(k) == v for k, v in sel.get("where", {}).items())
        }

    hits = choose(c["select"])
    den = choose(c["denominator"]) if "denominator" in c else {}
    domain = (set(hits), set(den))
    nums = list(hits.values())
    op = c["op"]
    if op == "count":
        return str(len(hits)), domain
    if op == "absent":
        return not hits, domain
    if not hits:
        return None, domain
    if op == "value" and len(nums) != 1:
        return None, domain
    if op == "rank":
        target = hits.get(c["target"])
        if target is None:
            return None, domain
        ordered = sorted(set(nums) if c["ties"] == "dense" else nums, reverse=True)
        return {"rank": ordered.index(target) + 1, "ties": nums.count(target)}, domain
    total = sum(nums)
    if "denominator" in c:
        if not sum(den.values()):
            return None, domain
        total /= sum(den.values())
    if op == "threshold":
        return total >= Fraction(c["limit"]), domain
    if op == "mean":
        total /= len(hits)
    if op == "max":
        total = max(nums)
    if op == "min":
        total = min(nums)
    return str(total), domain


def reference_pair(a, b, c):
    old, group1 = reference(a, c)
    new, group2 = reference(b, c)
    state = (
        UNKNOWN
        if old is None or new is None
        else RESULT
        if old != new
        else SET
        if group1 != group2
        else SAME
    )
    return (old, new, state)


def make(seed):
    rng = random.Random(seed)

    def row(k):
        return dict(
            id=str(k),
            year=rng.choice(["24", "25"]),
            market=rng.choice("ABC"),
            value=rng.choice(["1", "2", "0", "-1", "2.0", ".5", "20e-1"]),
        )

    a = [row(k) for k in range(1, 38)]
    b = [row(x["id"]) if rng.random() < 0.19 else dict(x) for x in a if rng.random() < 0.92]
    b.extend(row(i) for i in range(40, 40 + rng.randrange(5)))
    rng.shuffle(b)
    index = ["year", "market"] if seed % 3 else ["market"]
    plan = pair(a, b, before={"index": index}, after={"index": index})
    claims = []
    for g in "ABCD":
        where = {"market": g}
        if seed % 2:
            where["year"] = "25"
        selector = {"source": "s", "where": where}
        target = next((x["id"] for x in a if all(x[k] == v for k, v in where.items())), "55")
        for op in [
            "count",
            "absent",
            "sum",
            "mean",
            "max",
            "min",
            "ratio",
            "threshold",
            "value",
            "rank",
            "dense",
        ]:
            c = dict(id=g + "-" + op, op=op, select=selector)
            if op in ("rank", "dense"):
                c.update(op="rank", target=target, ties="dense" if op == "dense" else "competition")
            if op in ("threshold", "ratio"):
                c["denominator"] = {"source": "s", "where": {"year": "24"}}
            if op == "threshold":
                c.update(limit="0.25", cmp=">=")
            if op == "value":
                c["select"] = {**selector, "ids": [target]}
            claims.append(c)
    # A key selector without a dimension index, a partially intersecting list and an empty result.
    claims.extend(
        [
            dict(
                id="picked",
                op="count",
                select={"source": "s", "ids": ["1", "2", "3", "4", "40"], "where": {"market": "B"}},
            ),
            dict(id="all", op="absent", select={"source": "s", "ids": ["40", "41", "42"]}),
        ]
    )
    plan["claims"] = claims
    keymap = {x["id"]: x for x in a}
    newmap = {x["id"]: x for x in b}
    ops = [{"id": k, "_delete": True} for k in sorted(keymap.keys() - newmap.keys())]
    ops.extend(r for k, r in newmap.items() if keymap.get(k) != r)
    sha = hashlib.sha256(
        b"".join((json.dumps(x, sort_keys=True, separators=(",", ":")) + "\n").encode() for x in a)
    ).hexdigest()
    delta = {
        **plan,
        "after": {
            "s": dict(plan["after"]["s"], version="patch", format="patch", base_sha256=sha, rows=ops)
        },
    }
    return plan, delta


def check_case(seed):
    plan, delta = make(seed)
    expected = {
        c["id"]: reference_pair(plan["before"]["s"]["rows"], plan["after"]["s"]["rows"], c)
        for c in plan["claims"]
    }
    with TemporaryDirectory() as w:
        runs = []
        for manifest, full in [(plan, False), (delta, False), (plan, True)]:
            s = run(manifest, w, full=full, batch=1 + seed % 9)
            rows = list(results(w, s["job"]))
            seen = {r["id"]: (r["before"]["value"], r["after"]["value"], r["state"]) for r in rows}
            if expected != seen:
                raise AssertionError(
                    (
                        seed,
                        full,
                        {
                            k: (expected[k], seen.get(k))
                            for k in expected
                            if expected[k] != seen.get(k)
                        },
                    )
                )
            runs.append(rows)
        if runs[0] != runs[1] or runs[0] != runs[2]:
            raise AssertionError(("different assessments", seed))
    return len(expected)


class Properties(unittest.TestCase):
    def test_seeded_edits_moves_ties_additions_and_deletions(self):
        for seed in range(12):
            with self.subTest(seed=seed):
                self.assertEqual(check_case(seed), 46)
