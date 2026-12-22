"""Check retained receipts for consistency or compare a fresh scale run.

The checks are local. They do not repeat the long experiments or authenticate a publisher.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from reckonlint.contract import digest
from tests.cases import suite

RECORDS = ROOT / "benchmarks" / "results"
PROFILES = ("text-10k", "cluster-100k", "spread-100k", "cluster-200k")
MODES = ("incremental", "patch-full", "snapshot", "full")


def load(file):
    with file.open("rb") as f:
        return [json.loads(line) for line in f]


def retained_module(module):
    # Hash source bytes as data. Never import or run older implementations.
    if module in {"engine", "contract", "project", "storage"}:
        return RECORDS / ("rc1-" + module + ".txt")
    return ROOT / "reckonlint" / (module + ".py")


def code(components, *, historical_cli=False, retained=False):
    for module, expected in components.items():
        assert module in {"query", "storage", "engine", "contract", "project", "packet", "cli"}
        path = ROOT / "reckonlint" / (module + ".py")
        if retained:
            path = retained_module(module)
        if historical_cli and module == "cli":
            # Hash the archived bytes as data. Never import an earlier entry point.
            path = RECORDS / "rc1-cli.txt"
            assert expected == "91f22a27a34187bd053ad42660cae3d9b853bc840b6b448b94013b2beb575305"
        assert sha256(path.read_bytes()).hexdigest() == expected, module


def scale(file, *, retained=False):
    rows = load(file)
    assert [x["phase"] for x in rows] == [
        "config",
        "generate",
        "pause",
        "resume",
        "incremental",
        "output",
        "patch-full",
        "snapshot",
        "full",
        "match",
    ]
    by = {r["phase"]: r for r in rows}
    conf = by["config"]
    code(conf["components"], retained=retained)
    assert conf["benchmark_sha256"] == sha256((ROOT / "benchmarks/scale.py").read_bytes()).hexdigest()
    experiment = by["generate"]["value"]
    assert experiment["blocks"] == conf["documents"] * conf["width"]
    assert experiment["changed_docs"] * conf["width"] == experiment["changed_blocks"]
    assert by["pause"]["value"]["phase"] != "done"
    built = by["resume"]["value"]
    assert built["job"] == by["pause"]["value"]["job"]
    assert built["phase"] == "done" and built["states"] == {"unchanged": 100}
    source = built["inputs"]["before/sales"]
    assert source["records"] == experiment["blocks"]
    assert source["bundled_documents"] == experiment["logical_documents"] == conf["documents"]
    assert source["bytes"] == experiment["original_bytes"]
    groups = experiment["changed_groups"]
    for k in MODES:
        result = by[k]["value"]
        assert result["claims"] == result["checked"] == 100
        assert result["unknown"] == 0 and result["changed_keys"] == experiment["changed_blocks"]
        assert result["review"] == result["states"]["result_changed"] == groups
        assert result["after_reused"] == (0 if k.endswith("full") else 100 - groups)
        assert result["inputs"]["before/sales"] == source
    assert by["incremental"]["value"]["inputs"]["after/sales"]["bytes"] == experiment["delta_bytes"]
    assert by["match"]["oracle_checked"] == by["output"]["value"]["results"] == 100
    assert by["match"]["same_assessments"]
    assert len({by[k]["result_sha256"] for k in MODES}) == 1
    return by


def check_workflows():
    costs = []
    for label, budget in (("context", 12000), ("context-64k", 64000)):
        data = load(RECORDS / (label + ".jsonl"))
        assert len(data) == 6
        for row in data:
            assert row["budget_bytes"] == budget
            assert row["flagged"] == row["delivered_once"]
            for name, summary in (
                ("delivery", "packets_with_receipts"),
                ("inspect", "check_report_and_full_deltas"),
            ):
                calls = row["invocations"][name]
                assert len(calls) == row[summary]["processes"]
                for field in ("tokens", "bytes"):
                    assert sum(item[field] for item in calls) == row[summary][field]
            pages = [i for i in row["invocations"]["delivery"] if i["command"] != "ack"]
            assert len(pages) == row["verified_packets"]
            assert all(i["bytes"] <= budget for i in pages)
            assert sum(i["tokens"] for i in pages) == row["packets_only"]["tokens"]
            costs.append(
                {
                    "profile": row["profile"],
                    "budget": budget,
                    "tokens": row["packets_with_receipts"]["tokens"],
                }
            )
    return costs


def volume(file, documents=1_000_000, *, historical_cli=False):
    conf, generated, measured, replay, done = load(file)
    assert [x["phase"] for x in (conf, generated, measured, replay, done)] == [
        "config",
        "generate",
        "exercise",
        "raw_audit",
        "done",
    ]
    assert (
        conf["benchmark_sha256"] == sha256((ROOT / "benchmarks/volume.py").read_bytes()).hexdigest()
    )
    assert conf["generator_sha256"] == sha256((ROOT / "benchmarks/scale.py").read_bytes()).hexdigest()
    cold = measured["value"]
    code(cold["components"], historical_cli=historical_cli, retained=historical_cli)
    assert (
        cold["benchmark_sha256"]
        == sha256((ROOT / "benchmarks/one_request.py").read_bytes()).hexdigest()
    )
    assert (
        conf["documents"]
        == generated["value"]["logical_documents"]
        == cold["documents"]
        == replay["documents"]
        == documents
    )
    assert cold["blocks"] == replay["blocks"] == documents * 10
    assert cold["job"] == replay["job"]
    assert cold["base_bytes"] == generated["value"]["original_bytes"]
    assert cold["patch_bytes"] == generated["value"]["delta_bytes"]
    assert (
        cold["unquoted"] + 2
        == cold["selected"]
        == cold["changed_keys"]
        == replay["edits"]
        == documents // 10
    )
    assert cold["new_sum"] - cold["old_sum"] == replay["edits"]
    assert cold["flagged"] == 1 and cold["unknown"] == 0 and cold["after_reused"] == 99
    assert cold["all_edits_reconciled"] and cold["calls"]["cold"]["bytes"] <= cold["budget"]
    assert (
        replay["groups_checked"] == 100
        and replay["mismatches"] == 0
        and replay["objects_checked"] == 2
    )
    assert replay["totals_sha256"] == generated["value"]["oracle_sha256"]
    for key, parts in [
        ("packet_with_receipt", ("cold", "receipt")),
        ("all_relevant_deltas", ("cached", "review", "details")),
    ]:
        for field in ["tokens", "bytes"] if cold["counter"] else ["bytes"]:
            assert cold[key][field] == sum(cold["calls"][k][field] for k in parts)
    return cold


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--compare", type=Path, help="fresh scale directory with a complete metrics.jsonl"
    )
    args = cli.parse_args()
    if not __debug__:
        cli.error("enable Python assertions")
    profiles = {k: scale(RECORDS / (k + ".jsonl"), retained=True) for k in PROFILES}
    if args.compare:
        fresh = scale(args.compare / "metrics.jsonl")
        fields = ("distribution", "padding", "documents", "width")
        match = [
            p for p in profiles if all(profiles[p]["config"][k] == fresh["config"][k] for k in fields)
        ]
        if len(match) != 1:
            cli.error("use one of the four recorded profiles")
        old = profiles[match[0]]
        assert fresh["generate"]["value"] == old["generate"]["value"]
        for key in (*MODES, "resume"):
            assert fresh[key]["result_sha256"] == old[key]["result_sha256"]
        assert fresh["output"]["value"] == old["output"]["value"]
        print(
            json.dumps(
                {
                    "profile": match[0],
                    "matches_released_assessments": True,
                    "interrupted_phases": [k for k, v in fresh.items() if v.get("continued_attempt")],
                }
            )
        )
        return
    header, *methods = load(RECORDS / "comparison.jsonl")
    assert header["input_sha256"] == digest(list(suite())[:18])
    for m in methods:
        assert len(m["rows"]) == m["pairs"] == 18
        counts = Counter(row["category"] for row in m["rows"])
        assert all(m["counts"][k] == v for k, v in counts.items())
        assert m["covered"] == 18 - counts["not_mapped"]
        if m["method"] in ("incremental", "full"):
            assert m["counts"]["exact_states"] == 18 and counts == {"tp": 16, "tn": 2}
    edge = load(RECORDS / "boundary.jsonl")
    assert len(edge) == 12 and all(r["review"] == r["review_expected"] for r in edge)
    trials = load(RECORDS / "properties.jsonl")
    names = [retained_module(part) for part in ("contract", "engine", "query", "storage", "project")]
    names += [ROOT / "tests/test_properties.py", ROOT / "tests/cases.py"]
    stamp = sha256(b"".join(name.read_bytes() for name in names)).hexdigest()
    assert [r["start"] for r in trials] == list(range(2400, 2656, 8))
    for r in trials:
        assert r["end"] == r["start"] + 8 and r["stamp"] == stamp
        assert r["assertions"] == 368 and r["checked_variants"] == 3 and r["mismatch"] == 0
    [request] = load(RECORDS / "one-200k.jsonl")
    code(request["components"], historical_cli=True, retained=True)
    assert (
        request["benchmark_sha256"]
        == sha256((ROOT / "benchmarks/one_request.py").read_bytes()).hexdigest()
    )
    cold = profiles["cluster-200k"]["incremental"]["value"]
    assert request["job"] == cold["job"]
    assert request["base_bytes"] == cold["inputs"]["before/sales"]["bytes"]
    assert request["patch_bytes"] == cold["inputs"]["after/sales"]["bytes"]
    assert request["counter"] and request["encoding"] == "o200k_base"
    assert request["all_edits_reconciled"]
    assert request["blocks"] == 2_000_000 and request["changed_keys"] == 20_000
    assert request["unquoted"] + 2 == request["selected"] == request["changed_keys"]
    assert request["new_sum"] - request["old_sum"] == request["changed_keys"]
    assert request["after_reused"] == 99 and request["flagged"] == 1
    assert request["calls"]["cold"]["bytes"] <= request["budget"]
    for key, parts in [
        ("packet_with_receipt", ("cold", "receipt")),
        ("all_relevant_deltas", ("cached", "review", "details")),
    ]:
        for field in ["tokens", "bytes"]:
            assert request[key][field] == sum(request["calls"][k][field] for k in parts)
    large = volume(RECORDS / "volume-million.jsonl", historical_cli=True)
    assert large["counter"] and large["encoding"] == "o200k_base"
    [article] = load(RECORDS / "delivery.jsonl")
    code(article["components"], retained=True)
    assert article["same_assessments"]
    assert len(article["phases"]) == 4
    assert article["phases"][3]["pending"] == 0
    for i in (0, 2):
        delivery = article["phases"][i]["delivery"]
        assert delivery["unique"] == article["expected_edits"]
        assert delivery["largest_bytes"] <= article["budget_bytes"]
    for label, d in profiles.items():
        assert not any(v.get("continued_attempt") for v in d.values())
        print(
            json.dumps(
                {
                    "profile": label,
                    "retained_from": "0.1.0rc1",
                    "blocks": d["generate"]["value"]["blocks"],
                    "verdicts_sha256": d["incremental"]["result_sha256"],
                    "initial_s": round(d["pause"]["wall_s"] + d["resume"]["wall_s"], 3),
                    "patch_s": d["incremental"]["wall_s"],
                    "peak_rss_kib": max(r.get("max_rss_kib", 0) for r in d.values()),
                    "sampled_peak_bytes": max(
                        r.get("sampled_peak_tree_bytes", 0) for r in d.values()
                    ),
                }
            )
        )
    print(
        json.dumps(
            dict(
                methods=len(methods),
                boundary_cases=len(edge),
                articles=article["input_articles"],
                largest_input_blocks=large["blocks"],
                recorded_cli="0.1.0rc1",
                current_cli_sha256=sha256((ROOT / "reckonlint" / "cli.py").read_bytes()).hexdigest(),
                delivery=check_workflows(),
            )
        )
    )


if __name__ == "__main__":
    main()
