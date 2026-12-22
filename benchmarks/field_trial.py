"""Score paired, independently adjudicated local trials. No telemetry or timers.

Feed private JSONL per docs/field-trial.md. This module reports aggregates only.
It never reads a model transcript, opens a workspace or infers a ground truth.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def need(ok):
    if not ok:
        raise ValueError("inconsistent trial record")


def unique(pairs):
    result = {}
    for name, value in pairs:
        need(name not in result)
        result[name] = value
    return result


def integer(x):
    return type(x) is int and x >= 0


def score(stream):
    seen = set()
    totals = {arm: Counter() for arm in ("baseline", "assisted")}
    costs = ("setup_ms", "review_ms", "opened_sources")
    optional = ("tool_calls", "input_tokens")
    outcomes = ("unchanged", "review", "unknown")
    shared = Counter()
    for line, raw in enumerate(stream, 1):
        try:
            record = json.loads(raw, object_pairs_hook=unique)
            need(isinstance(record, dict) and set(record) == {"pair", "gold", *totals})
            name = record["pair"]
            need(isinstance(name, str) and name.strip() and name not in seen)
            seen.add(name)
            gold = record["gold"]
            need(isinstance(gold, dict) and gold)
            for key, item in gold.items():
                need(key.strip() and isinstance(item, dict) and set(item) == {"action", "critical"})
                need(item["action"] in outcomes and type(item["critical"]) is bool)
                shared["decisions"] += 1
                shared["critical_conditions"] += int(item["critical"])
                shared["requires_attention"] += int(item["action"] != "unchanged")
            for arm, v in totals.items():
                run = record[arm]
                need(isinstance(run, dict) and set(run) == {"decisions", *costs, *optional})
                need(all(integer(run[k]) for k in costs) and run["review_ms"] > 0)
                for k in costs:
                    v[k] += run[k]
                for k in optional:
                    need(run[k] is None or integer(run[k]))
                    if run[k] is not None:
                        v[k] += run[k]
                answers = run["decisions"]
                need(isinstance(answers, dict) and set(answers) == set(gold))
                for key, item in gold.items():
                    response = answers[key]
                    need(
                        isinstance(response, dict)
                        and set(response) == {"action", "support_ok", "condition_ok"}
                    )
                    action = response["action"]
                    need(action in outcomes and type(response["support_ok"]) is bool)
                    expected = item["action"]
                    correct = action == expected
                    v["correct_action"] += int(correct)
                    v["false_clean"] += int(action == "unchanged" and expected != "unchanged")
                    v["false_alert"] += int(action != "unchanged" and expected == "unchanged")
                    v["unknown"] += int(action == "unknown")
                    v["support_ok"] += int(response["support_ok"])
                    if item["critical"]:
                        need(type(response["condition_ok"]) is bool)
                        v["conditions_kept"] += int(response["condition_ok"])
                    else:
                        need(response["condition_ok"] is None)
                    v["fully_supported"] += int(
                        correct and response["support_ok"] and response["condition_ok"] is not False
                    )
            for k in optional:
                measured = [record[arm][k] is not None for arm in totals]
                need(measured[0] == measured[1])
                shared[k + "_pairs"] += int(measured[0])
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError, OverflowError):
            raise ValueError(f"invalid trial record on line {line}") from None
    need(seen)
    out = {"pairs": len(seen), **shared}
    for arm, v in totals.items():
        v["elapsed_ms"] = v["setup_ms"] + v["review_ms"]
        data = {**v, "conditions_kept": v["conditions_kept"]}
        for k in optional:
            if shared[k + "_pairs"] != len(seen):
                data[k] = None
        out[arm] = data
    out["schema"] = "paired-trial/1"
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("local_jsonl", type=Path)
    try:
        with cli.parse_args().local_jsonl.open("rb") as stream:
            result = score(stream)
        print(json.dumps(result, sort_keys=True))
    except (OSError, ValueError):
        cli.error("cannot read a complete paired trial. Check the private input locally")
