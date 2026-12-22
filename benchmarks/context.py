"""Measure bytes, optional offline o200k tokens and scripted CLI invocations.

There is no model or human in this benchmark. It measures explicit workflows,
including receipt writes, and makes no claims about prices or model tool calls.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.scale import generate
from reckonlint import __version__
from reckonlint.contract import dump

ASSET = "fb374d419588a4632f3f557e76b4b70aebbca790"
PIN = "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"


def tokenizer(cache):
    if not cache:
        return None
    data = (cache / ASSET).read_bytes()
    if sha256(data).hexdigest() != PIN:
        raise ValueError("unexpected o200k_base cache")
    os.environ["TIKTOKEN_CACHE_DIR"] = str(cache.resolve())
    import tiktoken

    # An offline cache is mandatory and the network is never a fallback.
    def guard(action, _):
        if action in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            raise RuntimeError("offline benchmark")

    sys.addaudithook(guard)
    return tiktoken.get_encoding("o200k_base")


def measure(name, plan, root, enc, budget):
    def cost(data):
        return [len(data), len(enc.encode_ordinary(data.decode())) if enc else None]

    def added(pairs):
        return dict(bytes=sum(x[0] for x in pairs), tokens=sum(x[1] for x in pairs) if enc else None)

    command = [sys.executable, "-B", "-m", "reckonlint"]
    manifest = json.loads(plan.read_bytes())
    files = {
        plan.parent / s["path"]
        for side in ("before", "after")
        for s in manifest[side].values()
        if "path" in s
    }
    inputs = added([cost(plan.read_bytes())] + [cost(f.read_bytes()) for f in sorted(files)])
    invocations = {"inspect": [], "delivery": []}

    def call(work, *args):
        t = time.perf_counter()
        proc = subprocess.run(
            [*command, *args, "--work", str(root / work)], cwd=ROOT, check=False, capture_output=True
        )
        seconds = time.perf_counter() - t
        if proc.returncode not in ({1} if args[0] == "check" else {0}):
            raise RuntimeError((args[0], proc.returncode, proc.stderr[:120]))
        raw = proc.stdout
        size, tokens = cost(raw)
        invocations[work].append(
            dict(command=args[0], bytes=size, tokens=tokens, wall_s=round(seconds, 5))
        )
        return raw

    def stats(label):
        rows = invocations[label]
        return dict(
            **added([(r["bytes"], r["tokens"]) for r in rows]),
            wall_s=round(sum(x["wall_s"] for x in rows), 4),
            processes=len(rows),
        )

    check = json.loads(call("inspect", "check", str(plan)))
    job = check["job"]
    flagged = call("inspect", "report", job, "--changes")
    labels = {x["id"]: x for x in map(json.loads, flagged.splitlines())}
    assert len(labels) == check["review"]
    for cid in labels:
        rows = [json.loads(x) for x in call("inspect", "trace", job, cid, "--changes").splitlines()]
        assert rows[0]["assessment"] == labels[cid]
        assert sum(x["kind"] == "metadata" for x in rows) >= 2
    pkt = call("delivery", "check", str(plan), "--packet-budget", str(budget))
    delivered = set()
    pages = 0
    packet_sizes = []
    while True:
        pages += 1
        assert len(pkt) <= budget
        packet_sizes.append(cost(pkt))
        block = json.loads(pkt)
        assert block["job"] == job and not block.get("blocked") and block["items"]
        for item in block["items"]:
            key = item["id"]
            assert key not in delivered
            delivered.add(key)
            x = labels[key]
            assert item["state"] == x["state"] and item["reasons"] == x["reasons"]
            assert item["was"] == x["before"]["value"] and item["now"] == x["after"]["value"]
            assert item["rule"] == x["rule"]
            for sid, spec in item["sources"].items():
                assert spec["scope"] == manifest["after"][sid]["scope"]
                assert spec.get("old_scope", spec["scope"]) == manifest["before"][sid]["scope"]
                assert spec["sha256"] == check["inputs"]["after/" + sid]["sha256"]
            for role, proof in item["proof"]["groups"].items():
                assert proof["count"] == proof["unquoted"] + len(proof["witnesses"])
                assert all(proof[k] == v for k, v in x["after"]["groups"][role].items())
        ack = json.loads(call("delivery", "ack", job, block["receipt"]))
        assert ack["acknowledged"] == len(block["items"]) and not ack["replay"]
        if not block["remaining"]:
            break
        pkt = call("delivery", "packet", job, "--budget", str(budget))
    assert delivered == labels.keys()
    return dict(
        profile=name,
        schema="script-cost/1",
        tool=__version__,
        python=sys.version.split()[0],
        budget_bytes=budget,
        encoding="o200k_base" if enc else None,
        tiktoken=version("tiktoken") if enc else None,
        claims=check["checked"],
        flagged=len(labels),
        verified_packets=pages,
        delivered_once=len(delivered),
        plan_and_distinct_files=inputs,
        flagged_report_only=added([cost(flagged)]),
        check_report_and_full_deltas=stats("inspect"),
        packets_only=added(packet_sizes),
        packets_with_receipts=stats("delivery"),
        invocations=invocations,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--o200k-cache", type=Path)
    p.add_argument("--budget", type=int, default=12000)
    p.add_argument("--documents", type=int, default=1000)
    args = p.parse_args()
    if args.documents < 100 or not __debug__:
        p.error("use at least 100 benchmark documents and enable assertions")
    enc = tokenizer(args.o200k_cache)
    files = {
        "demo": ROOT / "reckonlint/demo.json",
        "cldr": ROOT / "examples/cldr/plan.json",
        "population": ROOT / "examples/cldr/population.json",
        "docling": ROOT / "examples/docling/plan.json",
    }
    for label in [*files, "cluster", "spread"]:
        with TemporaryDirectory() as temp:
            root = Path(temp)
            plan = files.get(label)
            if not plan:
                generate(
                    SimpleNamespace(
                        folder=root, documents=args.documents, width=10, padding=0, distribution=label
                    )
                )
                plan = root / "snapshot.json"
            data = measure(label, plan, root, enc, args.budget)
            if label not in files:
                data["generated_documents"] = args.documents
            print(dump(data), flush=True)


if __name__ == "__main__":
    main()
