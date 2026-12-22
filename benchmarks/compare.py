"""Evaluate local projections of the same 18 pairs. No model, fetches or leaderboard.

Optional --with-tools requires docpull 6.12.0 and research-diff 0.7.2 in a
separate environment. Each adapter reports its own native outputs and coverage.
"""

from __future__ import annotations

import argparse
import json
import platform
import resource
import subprocess
import sys
from collections import Counter
from fractions import Fraction
from importlib import metadata
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from reckonlint import __version__, results, run
from reckonlint.contract import digest, dump
from tests.cases import SAME, suite
from tests.test_properties import reference

BASIC = ("source", "keyed-rows", "scoped-rows", "scoped-and-context", "full", "incremental")
TOOLS = ("passages", "passages-and-context", "input-metrics", "computed-metrics")


def projection(which, s, c):
    context = [s["state"], s["completeness"], s["scope"]]
    rows = s.get("rows")
    if which == "source":
        return digest([context, rows])
    if rows is None:
        return None
    if which != "keyed-rows":

        def selected(r):
            for selector in (c["select"], c.get("denominator")):
                if (
                    selector
                    and ("ids" not in selector or r["id"] in selector["ids"])
                    and all(r.get(k) == v for k, v in selector.get("where", {}).items())
                ):
                    return True
            return False

        rows = [r for r in rows if selected(r)]
    keyed = sorted(dump(r) for r in rows)
    return digest([context, keyed] if which == "scoped-and-context" else keyed)


def passages(a, b, *, with_context, folder, impact):
    url = "https://example.invalid/data"

    def format_page(s):
        head = [f"Table of observations. Coverage is {s['completeness']}."]
        if with_context:
            head.extend(f"The {k} is {v}." for k, v in s["scope"].items())
        body = [f"The recorded amount for key {r['id']} is {r['value']}." for r in s.get("rows", [])]
        return head, body

    head, body = format_page(a)
    # A rowless table only offers a header. Do not invent a sentence about absence.
    quotes = head + body if with_context or not body else body
    page = "\n\n".join(head + body)
    target = (
        ""
        if "rows" not in b
        else dump(
            dict(url=url, content="\n\n".join((line for lines in format_page(b) for line in lines)))
        )
        + "\n"
    )
    (folder / "documents.ndjson").write_text(target, encoding="utf-8")
    items = [
        dict(url=url, text=q, id=str(i), char_start=page.index(q), char_end=page.index(q) + len(q))
        for i, q in enumerate(quotes)
    ]
    report = impact(items=items, pack_dir=folder, semantic=False)
    states = [x["status"] for x in report["items"]]
    assert len(states) == len(items)
    # Count even reworded passages as a review signal, more sensitive than the default CLI policy.
    return any(s != "valid" for s in states), dict(Counter(states))


def metrics(a, b, c, derived, build):
    if not a.get("rows") and not derived:
        return None, "no old metric"
    if "rows" not in b:
        return None, "no current metrics"
    if len({r["id"] for r in b["rows"]}) != len(b["rows"]):
        return None, "ambiguous input"

    def values(s):
        if not derived:
            try:
                return {r["id"]: float(r["value"]) for r in s["rows"]}
            except ValueError:
                return None
        if s["completeness"] != "complete":
            return None
        try:
            value, _ = reference(s["rows"], c)
        except ValueError:
            return None
        if value is None:
            return None
        if isinstance(value, dict):
            return value
        return {"answer": float(Fraction(value))}

    before, after = values(a), values(b)
    if before is None or after is None:
        return None, "no valid metric"

    def node(kind):
        return dict(
            kind=kind, title="test", status="", files=[], sources=[], metrics={}, line=1, section=""
        )

    claim = node("claim")
    claim["expects"] = []
    nodes = {"C1": claim}
    for i, (k, v) in enumerate(before.items(), 1):
        eid = f"E{i}"
        item = node("experiment")
        if k in after:
            item["metrics"]["value"] = after[k]
        nodes[eid] = item
        claim["expects"].append(f"{eid} value == {v}")
    g = build({"nodes": nodes, "links": []}, {})
    state = g["nodes"]["C1"]["verdict"]
    return state != "supported", state


def method(which, cases):
    version = __version__
    if which.startswith("passages"):
        from docpull.impact import citation_impact

        version = metadata.version("docpull")
        if version != "6.12.0":
            raise RuntimeError("pin docpull==6.12.0")
    if which.endswith("metrics"):
        from research_diff.evidence import build

        version = metadata.version("research-diff")
        if version != "0.7.2":
            raise RuntimeError("pin research-diff==0.7.2")
    rows = []
    start = perf_counter()
    counts = Counter()
    size = 0
    with TemporaryDirectory() as td:
        root = Path(td)
        for name, plan, state, old, new in cases:
            a = plan["before"]["s"]
            b = plan["after"]["s"]
            c = plan["claims"][0]
            t = perf_counter()
            if which in ("full", "incremental"):
                w = root / name
                rep = run(plan, w, full=which == "full")
                (out,) = results(w, rep["job"])
                signal = out["requires_review"]
                native = out["state"]
                assert (native, out["before"]["value"], out["after"]["value"]) == (state, old, new)
                counts["exact_states"] += 1
                counts["evaluations"] += rep["evaluations"]
                counts["after_reused"] += rep["after_reused"]
                counts["unknown"] += rep["unknown"]
            elif which.startswith("passages"):
                signal, native = passages(
                    a, b, with_context=which.endswith("context"), folder=root, impact=citation_impact
                )
            elif which.endswith("metrics"):
                signal, native = metrics(a, b, c, which == "computed-metrics", build)
            else:
                signal = projection(which, a, c) != projection(which, b, c)
                native = "changed" if signal else "equal"
            flag = state != SAME
            label = (
                "not_mapped"
                if signal is None
                else ("tp" if flag else "fp")
                if signal
                else ("fn" if flag else "tn")
            )
            counts[label] += 1
            rows.append(
                dict(
                    case=name,
                    native=native,
                    review_signal=signal,
                    reference=state,
                    category=label,
                    wall_s=round(perf_counter() - t, 7),
                )
            )
            size = max(size, sum(f.stat().st_size for f in root.rglob("*") if f.is_file()))
    return {
        "method": which,
        "version": version,
        "pairs": len(rows),
        "covered": len(rows) - counts["not_mapped"],
        "counts": dict(counts),
        "wall_s": round(perf_counter() - start, 6),
        "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "retained_scratch_bytes": size,
        "rows": rows,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--with-tools", action="store_true")
    p.add_argument("--method", choices=BASIC + TOOLS)
    args = p.parse_args()
    cases = list(suite())[:18]
    if args.method:
        print(dump(method(args.method, cases)))
        return
    methods = BASIC + TOOLS if args.with_tools else BASIC
    print(
        dump(
            {
                "schema": "adapter-check/1",
                "platform": platform.system(),
                "arch": platform.machine(),
                "python": platform.python_version(),
                "input_sha256": digest(cases),
                "positives": sum(s != SAME for _, _, s, _, _ in cases),
                "pairs": len(cases),
                "tool_version": __version__,
            }
        ),
        flush=True,
    )
    for m in methods:
        cmd = [sys.executable, "-B", __file__, "--method", m]
        data = subprocess.check_output(cmd)
        print(dump(json.loads(data)), flush=True)


if __name__ == "__main__":
    main()
