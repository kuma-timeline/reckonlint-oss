"""Small exhaustive comparison over a declared input space. No samples or training.

Keep all 3^4 * 2^2 cases, including identity pairs, ties and cancellation.
Every method gets the correct scope. Edition IDs only are irrelevant.
"""

from __future__ import annotations

import json
import platform
import sqlite3
import sys
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reckonlint as rl

OPS = ("value", "sum", "threshold", "rank")


def answer(op, x, y):
    if op == "value":
        return str(x)
    if op == "sum":
        return str(x + y)
    if op == "threshold":
        return x + y >= 2
    return {"rank": 2 if y > x else 1, "ties": 2 if x == y else 1}


def domain():
    for a, b, x, y in product(range(3), repeat=4):
        for outside, note in product((0, 1), repeat=2):
            yield (a, b, 0, 0), (x, y, outside, note)


def fingerprint(key):
    return sha256(json.dumps(key, separators=(",", ":")).encode()).digest()


def specialized(op, v):
    # Independent, domain-specific fallback after an input hash changes.
    # This only implements the four formulas in this finite experiment.
    a, b = v[:2]
    if op == "value":
        return a
    if op == "sum":
        return sum((a, b))
    if op == "threshold":
        return sum((a, b)) > 1
    ranking = sorted([a, b], reverse=True)
    return ranking.index(a) + 1, ranking.count(a)


def signals(mode):
    out = {}
    for i, (old, new) in enumerate(domain()):
        # Generate all observations per case. Compare a hash once per scope.
        def keys(v):
            x, y, _, note = v
            if mode == "whole":
                return {"all": fingerprint(v)}
            return {
                "both": fingerprint((x, y, note)),
                "one": fingerprint((x, note)),
            }

        a, b = keys(old), keys(new)
        for op in OPS:
            scope = "all" if mode == "whole" else ("one" if op == "value" else "both")
            hit = a[scope] != b[scope]
            if mode == "handwritten" and hit:
                hit = old[-1] != new[-1] or specialized(op, old) != specialized(op, new)
            out[f"s{i}-{op}"] = hit
    return out


def matrix():
    claims = []
    first = []
    second = []
    oracle = {}
    for i, (old, new) in enumerate(domain()):
        group = f"s{i}"
        for rows, (x, y, z, footnote) in [(first, old), (second, new)]:
            for tag, v in zip("abz", (x, y, z), strict=True):
                rows.append(
                    dict(id=group + tag, value=str(v), footnote=str(footnote) if tag != "z" else "0")
                )
        for op in OPS:
            key = f"{group}-{op}"
            ids = [group + "a"] if op == "value" else [group + "a", group + "b"]
            rule = {"op": op, "id": key, "select": {"source": "grid", "ids": ids}}
            if op == "rank":
                rule.update(target=group + "a", ties="competition")
            elif op == "threshold":
                rule.update(cmp=">=", limit="2")
            before, after = answer(op, *old[:2]), answer(op, *new[:2])
            state = (
                "scope_or_definition_changed"
                if old[-1] != new[-1]
                else "result_changed"
                if before != after
                else "unchanged"
            )
            oracle[key] = (state, before, after)
            claims.append(rule)

    def src(rows, v):
        return {
            "grid": dict(
                version=v,
                rows=rows,
                state="available",
                captured_at="2026-01-01T10:00:00Z",
                schema_id="finite-grid/1",
                extractor={"id": "generated", "version": "1"},
                rights={
                    "reuse": "permitted",
                    "basis": "Invented integers",
                    "attribution": "ReckonLint grid",
                },
                scope=dict(
                    unit="points",
                    period="one trial",
                    region="synthetic",
                    population="A and B for pair queries, A for literals",
                    grouping="one group per case",
                    definition="integer score",
                    footnote="row-level protocol tag",
                    exception="none",
                    exclusion="Z outside the claim",
                ),
                evidence="Generator emits A, B, Z for every combination.",
                completeness="complete",
            )
        }

    return dict(
        schema="reckonlint/1",
        project="grid",
        before=src(first, "a"),
        after=src(second, "b"),
        claims=claims,
    ), oracle


def score(pred, oracle):
    if pred.keys() != oracle.keys():
        raise ValueError("coverage mismatch")
    counts = Counter()
    per_rule = {op: Counter() for op in OPS}
    for k, (state, _, _) in oracle.items():
        want = state != "unchanged"
        outcome = ("tp" if want else "fp") if pred[k] else ("fn" if want else "tn")
        counts[outcome] += 1
        per_rule[k.partition("-")[2]][outcome] += 1

    def table(c):
        return {k: c[k] for k in ("tp", "fp", "tn", "fn")}

    return {"all": table(counts), "per_rule": {k: table(c) for k, c in per_rule.items()}}


def main():
    p, oracle = matrix()
    record = dict(
        benchmark="all-pairs/1",
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        version=rl.__version__,
        platform=platform.system(),
        cases=sum(1 for _ in domain()),
        decisions=len(oracle),
        methods={},
    )
    for mode in ("whole", "scoped", "handwritten"):
        start = perf_counter()
        out = signals(mode)
        seconds = perf_counter() - start
        record["methods"][mode] = {"in_memory_seconds": seconds, **score(out, oracle)}
    for full in [False, True]:
        with TemporaryDirectory() as d:
            start = perf_counter()
            rep = rl.run(p, d, full=full)
            actual = {}
            predictions = {}
            for r in rl.results(d, rep["job"]):
                actual[r["id"]] = (r["state"], r["before"]["value"], r["after"]["value"])
                predictions[r["id"]] = r["requires_review"]
            seconds = perf_counter() - start
            if actual != oracle:
                raise ValueError(
                    f"case mismatch in {sum(v != actual.get(k) for k, v in oracle.items())} decisions"
                )
            record["methods"][rep["mode"]] = {
                "ledger_and_read_seconds": seconds,
                "ledger_bytes": sum(f.stat().st_size for f in Path(d).rglob("*") if f.is_file()),
                "state_and_values_match": True,
                "after_reused": rep["after_reused"],
                **score(predictions, oracle),
            }
    print(json.dumps(record, sort_keys=True))


if __name__ == "__main__":
    main()
