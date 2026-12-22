"""Paired offline measurement against the same complete, hand-checked articles.

Run from the unpacked source with Python 3.11+. Linux reports process peak RSS.
A fresh interpreter runs every stage. Ledger state carries to the next stage
of the same method only. No time attributed to a human is measured here.
"""

import argparse
import hashlib
import json
import os
import platform
import re
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
import tomllib
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

FILE = Path(__file__).resolve()
ROOT = FILE.parents[1]
METHODS = ("specific", "full", "incremental")
PHASES = ("initial", "update", "repaired", "wrong_quote")
CASES = {
    "ons": ROOT / "reckonlint/starter",
    "cldr": ROOT / "examples/cldr",
    "census": ROOT / "examples/census",
}
GOLD = json.loads(FILE.with_name("editorial-key.json").read_bytes())


def wire(item):
    return json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def size(folder):
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())


def normal(n):
    return format(Decimal(n.removesuffix("%")).normalize(), "f")


def stage(directory, case, phase):
    """All three adapters consume identical public inputs, down to the bytes."""
    source = CASES[case]
    gold = GOLD[case]
    text = (source / "brief.md").read_text(encoding="utf-8")
    cfg = (source / "reckonlint.toml").read_text(encoding="utf-8")
    spec = tomllib.loads(cfg)
    if phase == "initial":
        day = spec["after"]
        cfg = cfg.replace(f'after = "{day}"', f'after = "{spec["before"]}"')
        cfg, n = re.subn(rf"(?ms)^\[editions\.{day}\]\n.*?(?=^\[|\Z)", "", cfg)
        if n != 1:
            raise ValueError("fixture configuration changed")
    if phase in ("repaired", "wrong_quote"):
        names = [gold["focus"]]
        if phase == "wrong_quote":
            names.append("first" if case == "ons" else "then")
        for name in names:
            marker = f"<!--rl:{name}-->"
            shown = gold["truth"][name]["values"][0]
            text = text.replace(marker + shown, marker + gold["replacement"])
    directory.mkdir()
    payload = {"brief.md": text.encode(), "reckonlint.toml": cfg.encode()}
    for item in tomllib.loads(cfg)["editions"].values():
        name = item["path"]
        payload[name] = (source / name).read_bytes()
    for name, raw in payload.items():
        (directory / name).write_bytes(raw)
    return {
        "input": hashlib.sha256(
            wire({k: hashlib.sha256(b).hexdigest() for k, b in payload.items()})
        ).hexdigest(),
        "input_bytes": sum(map(len, payload.values())),
        "registry_bytes": len(payload["reckonlint.toml"]),
        "registry_nonempty_lines": sum(bool(s.strip()) for s in cfg.splitlines()),
        "marks": text.count("<!--rl:"),
    }


def expected(case, phase):
    out = {}
    for key, claim in GOLD[case]["truth"].items():
        pair = [normal(x) for x in claim["values"]]
        action = "keep"
        if phase == "initial":
            pair[1] = pair[0]
        elif key == GOLD[case]["focus"]:
            action = "review" if phase == "update" else "matches_update"
        elif phase == "wrong_quote" and key in ("then", "first"):
            action = "review"
        out[key] = dict(action=action, line=claim["line"], evidence=pair)
    return out


def worker(method, folder, ledger):
    cpu = time.process_time_ns()
    start = time.perf_counter_ns()
    sys.path.insert(0, str(ROOT))
    if method == "specific":
        from benchmarks.narrow import check

        def run():
            return check(folder), None
    else:
        from reckonlint import attention, brief, status

        def run():
            report = brief(folder, ledger, full=method == "full")
            if report["exit"] not in (0, 1):
                raise RuntimeError("unresolved observation")
            rows = {
                k: dict(
                    line=item["line"],
                    action=item["action"],
                    evidence=[normal(item["before"]), normal(item["after"])],
                )
                for k, item in report["items"].items()
            }
            return rows, report

    ready = time.perf_counter_ns()
    rows, report = run()
    end = time.perf_counter_ns()
    cpu_ns = time.process_time_ns() - cpu
    rss = None
    if sys.platform.startswith("linux"):
        import resource

        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    job = report["job"] if report else None
    native = len(wire(report)) if report else None
    focused = len(wire(attention(report))) if report else None
    info = {} if job is None else status(ledger, job)
    shortlist = {k: v for k, v in rows.items() if v["action"] == "review"}
    print(
        wire(
            dict(
                result=rows,
                cpu_ns=cpu_ns,
                import_ns=ready - start,
                check_ns=end - ready,
                peak_rss_bytes=rss,
                raw_report_bytes=native,
                attention_bytes=focused,
                all_bytes=len(wire(rows)),
                review_bytes=len(wire(shortlist)),
                review_items=len(shortlist),
                evaluations=info.get("evaluations"),
                after_reused=info.get("after_reused"),
                scratch_bytes=size(ledger),
            )
        ).decode()
    )


def trial(runs):
    if runs < 1:
        raise ValueError("use at least one repetition")
    # Rotate method and case order. No network or package manager runs.
    for repeat in range(runs):
        cases = list(CASES)
        for case in cases[repeat % 3 :] + cases[: repeat % 3]:
            with tempfile.TemporaryDirectory() as temp:
                home = Path(temp)
                for i, phase in enumerate(PHASES):
                    path = home / phase
                    stamp = stage(path, case, phase)
                    truth = expected(case, phase)
                    off = (repeat + i) % len(METHODS)
                    for method in METHODS[off:] + METHODS[:off]:
                        before = time.perf_counter_ns()
                        proc = subprocess.run(
                            [
                                sys.executable,
                                "-IB",
                                str(FILE),
                                "--worker",
                                method,
                                str(path),
                                str(home / method),
                            ],
                            capture_output=True,
                            cwd=home,
                            check=True,
                            timeout=120,
                            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                        )
                        wall = time.perf_counter_ns() - before
                        r = json.loads(proc.stdout)
                        actual = r["result"]
                        if set(actual) != set(truth):
                            raise RuntimeError("wrong coverage")
                        confusion = dict(tp=0, fp=0, fn=0, tn=0)
                        for k, e in truth.items():
                            flagged = actual[k]["action"] == "review"
                            correct = e["action"] == "review"
                            confusion[
                                ("t" if flagged == correct else "f") + ("p" if flagged else "n")
                            ] += 1
                        event = dict(
                            case=case,
                            phase=phase,
                            method=method,
                            rep=repeat,
                            wall_ns=wall,
                            **stamp,
                            **r,
                            **confusion,
                            exact=actual == truth,
                        )
                        yield event
                        if not event["exact"]:
                            raise RuntimeError(
                                f"Unexpected action, line or evidence at {case}/{phase}/{method}"
                            )


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["phase"], r["method"])].append(r)
    metrics = (
        "wall_ns",
        "cpu_ns",
        "import_ns",
        "check_ns",
        "peak_rss_bytes",
        "scratch_bytes",
        "all_bytes",
        "review_bytes",
        "review_items",
        "raw_report_bytes",
        "attention_bytes",
        "evaluations",
        "after_reused",
    )
    summary = []
    for (phase, method), records in groups.items():
        values = {
            k: statistics.median(r[k] for r in records)
            if all(r[k] is not None for r in records)
            else None
            for k in metrics
        }
        once = [r for r in records if r["rep"] == 0]
        summary.append(
            dict(
                phase=phase,
                method=method,
                median=values,
                timings=len(records),
                all_exact=all(r["exact"] for r in records),
                unique_cases=len(once),
                **{k: sum(r[k] for r in once) for k in ("tp", "tn", "fp", "fn")},
            )
        )
    return dict(
        schema="editorial-pairs/1",
        system=platform.system(),
        machine=platform.machine(),
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        rows=len(rows),
        summary=summary,
        human_time=None,
        agent_tokens=None,
        hosted_ci=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", nargs=3, help=argparse.SUPPRESS)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--log", type=Path, help="new JSONL path, never overwritten")
    args = parser.parse_args()
    if args.worker:
        method, folder, ledger = args.worker
        if method not in METHODS:
            parser.error("unknown method")
        worker(method, Path(folder), Path(ledger))
        return
    entries = []
    if args.log:
        with args.log.open("xb") as out:
            for event in trial(args.repeats):
                out.write(wire(event) + b"\n")
                out.flush()
                entries.append(event)
    else:
        entries = list(trial(args.repeats))
    print(json.dumps(summarize(entries), indent=2))


if __name__ == "__main__":
    main()
