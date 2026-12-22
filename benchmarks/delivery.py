"""Exercise many synthetic article bindings, an unacknowledged correction and a reversal.

This run uses actual SQLite storage and physical receipt writes, with no model.
Only use a scratch disk with ample room. Plans are in memory in this benchmark.
"""

import argparse
import hashlib
import json
import platform
import resource
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import reckonlint as rl
from examples.emit import trial
from reckonlint.contract import dump


def object_size(work):
    return sum(x.stat().st_size for x in work.rglob("*") if x.is_file())


def collect(work, job, budget, expected, prior=None):
    sent = set()
    sizes = []
    retries = 0
    t = perf_counter()
    while True:
        pkt = rl.packet(work, job, budget=budget)
        if pkt.get("blocked"):
            raise ValueError(f"choose a budget of at least {pkt['required']} bytes")
        assert pkt["items"]
        sizes.append(len((dump(pkt) + "\n").encode()))
        assert sizes[-1] <= budget
        if len(sizes) == 1:
            # Drop one response. Repeat the exact bytes before confirming it.
            assert rl.packet(work, job, budget=budget) == pkt
            retries += 1
        for item in pkt["items"]:
            key = item["id"]
            assert key in expected and key not in sent
            sent.add(key)
            assert item["state"] == "result_changed"
            assert item.get("unacknowledged_since") == prior
            assert item["now"] == expected[key][0]
            assert item["rule"]["outputs"] == [expected[key][1]]
            assert item["proof"]["groups"]["main"]["unquoted"] == 0
        assert pkt["remaining"] == len(expected) - len(sent)
        ack = rl.acknowledge(work, job, pkt["receipt"])
        assert not ack["replay"] and ack["acknowledged"] == len(pkt["items"])
        if len(sizes) == 1:
            assert rl.acknowledge(work, job, pkt["receipt"])["replay"]
        if not pkt["remaining"]:
            break
    assert sent == expected.keys()
    assert not rl.packet(work, job, budget=budget)["items"]
    return dict(
        unique=len(sent),
        pages=len(sizes),
        packet_bytes=sum(sizes),
        largest_bytes=max(sizes),
        forced_redeliveries=retries,
        wall_s=round(perf_counter() - t, 5),
    )


def exercise(n, budget, work):
    plan, stats = trial(n)
    first = plan["after"]["sales"]
    expected = {f"claim-{i}": (str(10001 + i), f"summary-{i}.md#total") for i in range(0, n, 100)}
    changed = len(expected)
    start = perf_counter()
    phases = []

    def check(name, *, full=False):
        t = perf_counter()
        result = rl.run(plan, work, full=full)
        elapsed = round(perf_counter() - t, 5)
        assert result["phase"] == "done"
        assert result["checked"] == n
        assert result["changed_keys"] == result["review"] == changed
        assert result["unknown"] == 0
        assert result["pending"] == (0 if full else changed)
        assert result["after_reused"] == (0 if full else n - changed)
        actual = {(e["claim"], e["output"]) for e in rl.impact(work, result["job"])}
        assert actual == {(k, p[1]) for k, p in expected.items()}
        phases.append(
            dict(
                phase=name,
                job=result["job"],
                review=result["review"],
                evaluations=result["evaluations"],
                reused=result["after_reused"],
                pending=result["pending"],
                check_wall_s=elapsed,
            )
        )
        return result["job"]

    a = check("first")
    phases[-1]["delivery"] = collect(work, a, budget, expected)
    changed_rows = [
        dict(x, value=str(int(x["value"]) + int(i % 100 == 0))) for i, x in enumerate(first["rows"])
    ]
    plan["before"]["sales"] = first
    plan["after"]["sales"] = dict(first, version="03", rows=changed_rows)
    b = check("skipped")
    # Leave the entire second edition unacknowledged.
    plan["before"]["sales"] = plan["after"]["sales"]
    plan["after"]["sales"] = dict(first, version="04")
    c = check("return")
    phases[-1]["delivery"] = collect(work, c, budget, expected, prior=b)
    d = check("full", full=True)

    def fingerprint(job):
        h = hashlib.sha256()
        for x in rl.results(work, job):
            h.update((dump(x) + "\n").encode())
        return h.hexdigest()

    result = fingerprint(d)
    assert fingerprint(c) == result
    return dict(
        schema="article-queue/1",
        tool=rl.__version__,
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        os=platform.system(),
        budget_bytes=budget,
        engine_sha256=hashlib.sha256((ROOT / "reckonlint/engine.py").read_bytes()).hexdigest(),
        components={
            k: hashlib.sha256((ROOT / "reckonlint" / (k + ".py")).read_bytes()).hexdigest()
            for k in ("contract", "storage", "engine", "query", "project", "packet")
        },
        **stats,
        phases=phases,
        assessment_sha256=result,
        same_assessments=True,
        journal_bytes=object_size(work),
        wall_s=round(perf_counter() - start, 5),
        max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--articles", type=int, default=1000)
    parser.add_argument("--budget", type=int, default=12000)
    parser.add_argument("--scratch", type=Path)
    a = parser.parse_args()
    if not __debug__ or a.articles < 1 or a.budget < 1:
        parser.error("enable assertions and use positive counts")
    with TemporaryDirectory(dir=a.scratch) as path:
        print(json.dumps(exercise(a.articles, a.budget, Path(path)), sort_keys=True))
