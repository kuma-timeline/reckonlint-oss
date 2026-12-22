"""Cold CLI check with one review packet, independently compared with full deltas.

Run only on a generated, trusted cluster profile. No model is called. The
work directory stays available so a reviewer can inspect the local sources.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import resource
import shutil
import sqlite3
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.context import tokenizer
from benchmarks.scale import generate, size
from reckonlint import __version__


def exercise(root, prepared, documents, budget, cache):
    assert __debug__
    rule_count = 100
    root.mkdir(mode=0o700)
    if prepared is None:
        if shutil.disk_usage(root).free < documents * 8000 + 512 * 1024**2:
            raise RuntimeError("choose a larger scratch volume")
        prepared = root
        generate(
            SimpleNamespace(
                folder=root, documents=documents, width=10, padding=0, distribution="cluster"
            )
        )
    plan = prepared / "incremental.json"
    oracle = json.loads((prepared / "oracle.json").read_bytes())
    expected = {k: v for k, v in oracle.items() if v[0] != v[1]}
    assert len(oracle) == rule_count and list(expected) == ["total-00"]
    work = root / "ledger"
    invocations = {}
    enc = None

    def call(label, *args, exit=0):
        nonlocal enc
        begin = perf_counter()
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "reckonlint", *map(str, args), "--work", str(work)],
            cwd=ROOT,
            capture_output=True,
            check=False,
        )
        elapsed = perf_counter() - begin
        if proc.returncode != exit:
            raise RuntimeError((label, proc.returncode, "inspect jobs before any retry"))
        raw = proc.stdout
        # Do not let a preloaded tokenizer inflate the first child's high-water
        # mark on platforms where a freshly forked process inherits it.
        if label == "cold":
            enc = tokenizer(cache)
        invocations[label] = dict(
            command=args[0],
            exit=exit,
            wall_s=round(elapsed, 5),
            bytes=len(raw),
            tokens=len(enc.encode_ordinary(raw.decode())) if enc else None,
            stdout_sha256=hashlib.sha256(raw).hexdigest(),
        )
        return raw

    first = call("cold", "check", plan, "--packet-budget", budget, exit=1)
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    assert len(first) <= budget
    packet = json.loads(first)
    job = packet["job"]
    assert packet["remaining"] == 0 and not packet.get("blocked")
    (item,) = packet["items"]
    key = item["id"]
    assert key == "total-00" and item["state"] == "result_changed"
    assert [item["was"], item["now"]] == expected[key]
    assert item["more_changes"]
    assert packet["overview"]["checked"] == rule_count and packet["overview"]["unknown"] == 0
    summary = json.loads(call("cached", "check", plan, exit=1))
    assert summary["job"] == job and summary["review"] == 1 and summary["pending"] == 1
    base = summary["inputs"]["before/sales"]
    patch = summary["inputs"]["after/sales"]
    assert base["bundled_documents"] == documents and base["records"] == documents * 10
    assert summary["changed_keys"] == patch["records"] == documents // 10
    assert item["sources"]["sales"]["sha256"] == patch["sha256"]
    assert item["sources"]["sales"]["old_sha256"] == base["sha256"]
    (review,) = map(json.loads, call("review", "report", job, "--changes").splitlines())
    assert (
        review["id"] == key
        and review["rule"] == item["rule"]
        and review["reasons"] == item["reasons"]
    )
    proof = item["proof"]["groups"]["main"]
    assert proof["count"] == proof["unquoted"] + len(proof["witnesses"]) == documents // 10
    assert all(proof[k] == v for k, v in review["after"]["groups"]["main"].items())
    keys = set()
    old = new = 0
    for event in map(json.loads, call("details", "trace", job, key, "--changes").splitlines()):
        if "key" not in event:
            continue
        assert event["kind"] == "edited" and event["key"] not in keys
        assert event["before"]["in_scope"] and event["after"]["in_scope"]
        keys.add(event["key"])
        old += int(event["before"]["row"]["value"])
        new += int(event["after"]["row"]["value"])
    assert len(keys) == patch["records"]
    assert [str(old), str(new)] == expected[key]
    assert all(x["key"] in keys for x in item["example_changes"])
    ack = json.loads(call("receipt", "ack", job, packet["receipt"]))
    assert ack["acknowledged"] == 1 and not ack["replay"]
    assert not json.loads(call("post_ack_probe", "packet", job, "--budget", budget))["items"]

    def total(labels):
        return dict(
            processes=len(labels),
            bytes=sum(invocations[k]["bytes"] for k in labels),
            tokens=sum(invocations[k]["tokens"] for k in labels) if enc else None,
        )

    return dict(
        schema="cold-check/1",
        tool=__version__,
        benchmark_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        components={
            name: hashlib.sha256((ROOT / "reckonlint" / (name + ".py")).read_bytes()).hexdigest()
            for name in ("contract", "storage", "engine", "project", "query", "packet", "cli")
        },
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        os=platform.system(),
        documents=documents,
        blocks=base["records"],
        changed_keys=len(keys),
        base_bytes=base["bytes"],
        patch_bytes=patch["bytes"],
        inputs=sum([plan.stat().st_size, base["bytes"], patch["bytes"]]),
        counter=version("tiktoken") if enc else None,
        encoding="o200k_base" if enc else None,
        budget=budget,
        job=job,
        claim_count=summary["checked"],
        flagged=summary["review"],
        after_reused=summary["after_reused"],
        unknown=summary["unknown"],
        target=key,
        old_sum=old,
        new_sum=new,
        all_edits_reconciled=True,
        selected=proof["count"],
        unquoted=proof["unquoted"],
        preview_changes=len(item["example_changes"]),
        cold_max_rss_kib=rss,
        journal_bytes=size(work),
        calls=invocations,
        packet_with_receipt=total(["cold", "receipt"]),
        all_relevant_deltas=total(["cached", "review", "details"]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    parser.add_argument(
        "--prepared", type=Path, help="existing cluster generator folder with matching count"
    )
    parser.add_argument("--documents", type=int, default=1000)
    parser.add_argument("--budget", type=int, default=12000)
    parser.add_argument("--o200k-cache", type=Path)
    args = parser.parse_args()
    if args.documents < 100 or args.documents % 100 or not __debug__:
        parser.error("use a positive multiple of 100 documents and enable assertions")
    prepared = args.prepared.resolve() if args.prepared else None
    print(
        json.dumps(
            exercise(
                args.new_directory.resolve(),
                prepared,
                args.documents,
                args.budget,
                args.o200k_cache,
            ),
            sort_keys=True,
        )
    )
