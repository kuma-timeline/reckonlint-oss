"""Generate deterministic *logical* documents, then benchmark isolated local processes.

Run from the checkout: python benchmarks/scale.py /new/scratch --documents 10000
No original Web documents are used. Keep the directory for inspection or a restart.
"""

import argparse
import hashlib
import json
import os
import platform
import resource
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import reckonlint as rl
from reckonlint.contract import dump
from reckonlint.storage import filehash


def bench(unit, fn):
    t = time.perf_counter()
    cpu = time.process_time()
    value = fn()
    return {
        "phase": unit,
        "wall_s": round(time.perf_counter() - t, 5),
        "cpu_s": round(time.process_time() - cpu, 5),
        "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "value": value,
    }


def size(folder):
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()) if folder.exists() else 0


def generate(args):
    root = args.folder
    n = args.documents
    width = args.width
    padding = "-" * args.padding
    expected = [0] * 100
    added = [0] * 100
    changed_docs = 0
    base = root / "base.jsonl"
    patch = root / "delta.jsonl"
    updated = root / "updated.jsonl"
    with base.open("wb") as f, patch.open("wb") as p, updated.open("wb") as g:
        for i in range(n):
            d = f"d{i:09}"
            bucket = i % 100
            rows = []
            for j in range(width):
                v = 13 + ((i * 1009 + j * 23) % 90001)
                expected[bucket] += v
                r = {
                    "id": f"{d}.{j:03}",
                    "market": str(bucket),
                    "value": str(v),
                    "period": "2025",
                    "part": j,
                }
                if padding:
                    r["memo"] = padding
                rows.append(r)
            pack = {"doc": d, "blocks": rows}
            line = (dump(pack) + "\n").encode()
            f.write(line)
            selected = bucket == 0 if args.distribution == "cluster" else bucket == (i // 100) % 100
            if selected:
                changed_docs += 1
                for row in rows:
                    row["value"] = str(int(row["value"]) + 1)
                    added[bucket] += 1
                    p.write((dump({"doc": d, **row}) + "\n").encode())
                line = (dump(pack) + "\n").encode()
            g.write(line)
    source = json.loads((ROOT / "reckonlint/demo.json").read_text())["before"]["sales"]
    source.pop("rows")
    source.update(index=["market"], format="bundles", path=base.name, sha256=filehash(base))
    after = dict(
        source,
        path=patch.name,
        format="patch",
        base_sha256=source["sha256"],
        sha256=filehash(patch),
        version="patched",
    )
    rebuilt = dict(source, path=updated.name, sha256=filehash(updated), version="full")
    claims = [
        dict(
            id=f"total-{i:02}",
            op="sum",
            title=f"Total for market {i}",
            expected=str(expected[i]),
            select={"source": "sales", "where": {"market": str(i)}},
        )
        for i in range(100)
    ]
    plan = {
        "schema": "reckonlint/1",
        "project": "scale",
        "claims": claims,
        "before": {"sales": source},
    }
    for name, s in (
        ("initial", source),
        ("incremental", after),
        ("snapshot", rebuilt),
        ("full", rebuilt),
    ):
        (root / (name + ".json")).write_text(dump(dict(plan, after={"sales": s})))
    oracle = {f"total-{i:02}": [str(v), str(v + added[i])] for i, v in enumerate(expected)}
    (root / "oracle.json").write_text(dump(oracle))
    return {
        "logical_documents": n,
        "blocks": width * n,
        "changed_docs": changed_docs,
        "changed_groups": sum(bool(x) for x in added),
        "changed_blocks": sum(added),
        "original_bytes": base.stat().st_size,
        "delta_bytes": patch.stat().st_size,
        "oracle_sha256": filehash(root / "oracle.json"),
    }


def child(args):
    root = args.folder
    work = root / "ledger"
    phase = args.phase
    oracle = json.loads((root / "oracle.json").read_text())

    def assess():
        if phase == "resume":
            job = json.loads((root / "pause.job").read_text())
            r = rl.resume(work, job)
        else:
            name = {"pause": "initial", "patch-full": "incremental"}.get(phase, phase)
            r = rl.run(
                root / (name + ".json"),
                work,
                full=phase in ("full", "patch-full"),
                batches=1 if phase == "pause" else None,
            )
        return r

    if phase == "output":
        r = rl.status(work, (root / "incremental.job").read_text())

        def export():
            h = hashlib.sha256()
            length = n = 0
            for row in rl.results(work, r["job"]):
                b = (dump(row) + "\n").encode()
                h.update(b)
                length += len(b)
                n += 1
            return {"sha256": h.hexdigest(), "bytes": length, "results": n}

        print(dump(bench("output", export)))
        return
    rec = bench(phase, assess)
    result = rec["value"]
    if phase == "pause":
        assert result["phase"] != "done" and result.get("paused")
        (root / "pause.job").write_text(dump(result["job"]))
    else:
        assert result["phase"] == "done", result
        norm = []
        for row in rl.results(work, result["job"]):
            old, new = oracle[row["id"]]
            if phase in ("initial", "resume"):
                new = old
            assert row["before"]["value"] == old and row["after"]["value"] == new, row
            assert row["state"] == ("unchanged" if old == new else "result_changed")
            norm.append(row)
        assert len(norm) == 100
        rec["result_sha256"] = hashlib.sha256(dump(norm).encode()).hexdigest()
        (root / (phase + ".job")).write_text(result["job"])
    rec["journal_bytes"] = size(work)
    print(dump(rec))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--documents", type=int, default=10000)
    p.add_argument("--width", type=int, default=10)
    p.add_argument("--padding", type=int, default=0)
    p.add_argument("--distribution", choices=["cluster", "spread"], default="cluster")
    p.add_argument(
        "--phase",
        choices=["pause", "resume", "incremental", "patch-full", "snapshot", "full", "output"],
    )
    p.add_argument("--continue-run", action="store_true")
    args = p.parse_args()
    if not __debug__:
        p.error("assertions must be enabled")
    if args.phase:
        return child(args)
    require = args.documents >= 100 and args.width >= 1 and args.padding >= 0
    if not require:
        p.error("benchmark requires >=100 documents and positive width")
    root = args.folder.resolve()
    args.folder = root
    root.mkdir(mode=0o700, parents=True, exist_ok=args.continue_run)
    run = root / "metrics.jsonl"
    config = {
        "documents": args.documents,
        "width": args.width,
        "padding": args.padding,
        "distribution": args.distribution,
        "benchmark_sha256": filehash(Path(__file__)),
        "components": {
            name: filehash(ROOT / "reckonlint" / (name + ".py"))
            for name in ("storage", "query", "engine", "project", "contract")
        },
    }
    log = [json.loads(x) for x in run.read_text().splitlines()] if run.exists() else []

    def record(rec):
        log.append(rec)
        with run.open("a") as f:
            f.write(dump(rec) + "\n")
            f.flush()
            os.fsync(f.fileno())
        print(rec["phase"], rec.get("wall_s"), rec.get("max_rss_kib"), flush=True)

    if not log:
        if any(root.iterdir()):
            p.error("start in a new directory")
        record(
            dict(
                phase="config",
                **config,
                python=platform.python_version(),
                sqlite=sqlite3.sqlite_version,
                os=platform.system(),
                architecture=platform.machine(),
                tool=rl.__version__,
                cpu_visible=os.cpu_count(),
            )
        )
    elif any(log[0][k] != v for k, v in config.items()):
        p.error("configuration differs")
    phases = {x["phase"]: x for x in log}
    if "generate" not in phases:
        # Estimate with headroom for the materialized oracle, temporary indexes and WAL.
        estimate = args.documents * (1000 + args.width * (1200 + args.padding * 7))
        if shutil.disk_usage(root).free < estimate + 512 * 1024**2:
            p.error("insufficient reserve for this benchmark")
        record(bench("generate", lambda: generate(args)))
    for phase in ("pause", "resume", "incremental", "output", "patch-full", "snapshot", "full"):
        if phase in phases:
            continue
        marker = root / ("." + phase + ".started")
        continued = marker.exists()
        if not continued:
            marker.touch(exist_ok=False)
        cmd = [sys.executable, "-B", __file__, str(root), "--phase", phase]
        end = threading.Event()
        peak = [size(root)]

        def monitor(end=end, peak=peak):
            while not end.wait(0.25):
                try:
                    peak[0] = max(peak[0], size(root))
                except FileNotFoundError:
                    pass

        worker = threading.Thread(target=monitor, daemon=True)
        worker.start()
        started = time.perf_counter()
        try:
            rec = json.loads(subprocess.check_output(cmd, text=True))
        finally:
            end.set()
            worker.join()
        # Never present the tail of an interrupted phase as a whole-run time.
        rec["continued_attempt"] = continued
        rec["process_wall_s"] = round(time.perf_counter() - started, 5)
        rec["sampled_peak_tree_bytes"] = max(peak[0], size(root))
        record(rec)
        marker.unlink()
    records = {r["phase"]: r for r in log}
    assert (
        len({records[p]["result_sha256"] for p in ("incremental", "patch-full", "snapshot", "full")})
        == 1
    )
    for name in ["incremental", "snapshot"]:
        assert (
            records[name]["value"]["after_reused"]
            == 100 - records["generate"]["value"]["changed_groups"]
        )
    if "match" not in phases:
        record(
            {
                "phase": "match",
                "same_assessments": True,
                "oracle_checked": 100,
                "disk_including_inputs_bytes": size(root),
            }
        )


if __name__ == "__main__":
    main()
