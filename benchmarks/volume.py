"""Two-volume cold check with a separate streaming audit of all the raw records.

Use a fresh private directory for the journal. Temporary generator inputs may
live on a different device. For a RAM-backed input volume, budget its space in
addition to process RSS. An interrupted cold timing is never published.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import reckonlint as rl
from benchmarks.one_request import exercise
from benchmarks.scale import generate, size


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inspect(work, documents):
    """Reconstruct all group totals from raw objects, without cached rows or the generator."""
    started = perf_counter()
    [entry] = rl.jobs(work)
    job = entry["id"]
    status = rl.status(work, job)
    assert status["phase"] == "done" and status["current"]
    assert status["claims"] == status["checked"] == 100
    assert status["unknown"] == 0 and status["review"] == 1
    assert status["changed_keys"] == documents // 10
    records = status["inputs"]
    base = work / "objects" / records["before/sales"]["sha256"]
    delta = work / "objects" / records["after/sales"]["sha256"]
    assert digest(base) == base.name and digest(delta) == delta.name
    before = [0] * 100
    after = [0] * 100
    edits = packs = blocks = 0
    with base.open("rb") as stream, delta.open("rb") as changes:
        for i, raw in enumerate(stream):
            pack = json.loads(raw)
            doc = f"d{i:09}"
            assert pack["doc"] == doc and len(pack["blocks"]) == 10
            packs += 1
            group = i % 100
            for j, row in enumerate(pack["blocks"]):
                assert row["id"] == f"{doc}.{j:03}"
                assert row["market"] == str(group) and row["part"] == j and row["period"] == "2025"
                blocks += 1
                before[group] += int(row["value"])
                if group == 0:
                    replacement = json.loads(next(changes))
                    assert replacement == dict(row, doc=doc, value=str(int(row["value"]) + 1))
                    edits += 1
                    row = replacement
                after[group] += int(row["value"])
        assert next(changes, None) is None
    assert packs == documents and blocks == documents * 10 and edits == blocks // 100
    expected = {
        f"total-{k:02}": [str(a), str(b)] for k, (a, b) in enumerate(zip(before, after, strict=True))
    }
    got = {}
    for assessment in rl.results(work, job):
        key = assessment["id"]
        assert key not in got
        got[key] = [assessment[side]["value"] for side in ("before", "after")]
        assert assessment["state"] == ("result_changed" if key == "total-00" else "unchanged")
        for side in ("before", "after"):
            assert assessment[side]["groups"]["main"]["count"] == blocks // 100
    assert got == expected
    return {
        "phase": "raw_audit",
        "job": job,
        "documents": packs,
        "blocks": blocks,
        "edits": edits,
        "objects_checked": 2,
        "groups_checked": len(got),
        "mismatches": 0,
        "totals_sha256": hashlib.sha256(
            json.dumps(got, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "wall_s": round(perf_counter() - started, 5),
    }


def run(folder, staging, n, cache):
    # Budget the full input generator (both snapshots and a patch), the cold
    # workspace, and a margin on each device. This is an experiment estimate.
    reserve = 512 * 1024**2
    temp = n * 1800
    ledger = n * 3400
    same = folder.parent.stat().st_dev == staging.stat().st_dev
    a = shutil.disk_usage(folder.parent).free
    b = shutil.disk_usage(staging).free
    if a < reserve + ledger + (temp if same else 0) or b < reserve + temp:
        raise ValueError("choose volumes with more free space")
    folder.mkdir(mode=0o700)

    def record(row):
        with (folder / "metrics.jsonl").open("a") as out:
            print(json.dumps(row, sort_keys=True), file=out, flush=True)
            os.fsync(out.fileno())
        print(row["phase"], row.get("wall_s"), flush=True)

    record(
        dict(
            phase="config",
            schema="volume-check/1",
            tool=rl.__version__,
            documents=n,
            staging_separate=not same,
            available_work_bytes=a,
            available_staging_bytes=b,
            benchmark_sha256=digest(Path(__file__)),
            generator_sha256=digest(ROOT / "benchmarks/scale.py"),
        )
    )
    t = perf_counter()
    with TemporaryDirectory(dir=staging) as d:
        generated = generate(
            SimpleNamespace(folder=Path(d), documents=n, width=10, padding=0, distribution="cluster")
        )
        record(
            dict(
                phase="generate",
                value=generated,
                staged_bytes=size(Path(d)),
                wall_s=round(perf_counter() - t, 5),
            )
        )
        now = perf_counter()
        outcome = exercise(folder / "trial", Path(d), n, 12000, cache)
        record(
            dict(
                phase="exercise",
                value=outcome,
                wall_s=round(perf_counter() - now, 5),
                controller_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
        )
    audit = inspect(folder / "trial/ledger", n)
    assert audit["job"] == outcome["job"]
    assert audit["totals_sha256"] == generated["oracle_sha256"]
    record(audit)
    record(dict(phase="done", wall_s=round(perf_counter() - t, 5), retained_bytes=size(folder)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--documents", type=int, default=1000, help="positive multiple of 100")
    p.add_argument("--staging", type=Path, help="existing parent for temporary synthetic inputs")
    p.add_argument("--o200k-cache", type=Path)
    p.add_argument("--audit-only", action="store_true", help="audit a finished job from its journal")
    a = p.parse_args()
    if not __debug__ or a.documents < 100 or a.documents % 100:
        p.error("enable assertions and supply a positive multiple of 100")
    dest = a.folder.resolve()
    if a.audit_only:
        print(json.dumps(inspect(dest / "trial/ledger", a.documents), sort_keys=True))
    else:
        staged = a.staging.resolve() if a.staging else dest.parent
        if not dest.parent.is_dir() or not staged.is_dir() or dest.exists():
            p.error("choose a fresh folder with existing parents")
        run(dest, staged, a.documents, a.o200k_cache)
