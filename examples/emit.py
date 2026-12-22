"""Emit local claim bindings from the same typed objects used to render a report.

The constructed source has no external data. Running this prints a plan to
stdout. An editor still owns the shared scope, cutoff and coverage declarations.
"""

import argparse
import json
import sys
from pathlib import Path
from time import perf_counter


def bindings(articles):
    for x in articles:
        # Trust only structured fields from the publishing pipeline.
        yield {
            "id": x["id"],
            "title": x["title"],
            "op": "value",
            "select": {"source": "sales", "ids": [x["seller"]], "where": {"year": x["year"]}},
            "expected": x["published_amount"],
            "outputs": [x["output"]],
        }


def trial(n):
    if n < 1:
        raise ValueError("choose a positive number of example articles")
    source = json.loads(
        (Path(__file__).resolve().parents[1] / "reckonlint" / "demo.json").read_bytes()
    )["before"]["sales"]
    old = []
    new = []
    articles = []
    for i in range(n):
        seller = f"item-{i:07}"
        amount = str(10000 + i)
        fact = {"id": seller, "value": amount, "year": "2025"}
        old.append(fact)
        new.append(dict(fact, value=str(int(amount) + int(i % 100 == 0))))
        articles.append(
            {
                "id": f"claim-{i}",
                "output": f"summary-{i}.md#total",
                "seller": seller,
                "year": "2025",
                "published_amount": amount,
                "title": f"Recorded units for {seller}",
            }
        )
    t = perf_counter()
    rules = list(bindings(articles))
    duration = perf_counter() - t
    # Check the binding against the upstream record and original article.
    for fact, article, c in zip(old, articles, rules, strict=True):
        if not (
            c["expected"] == fact["value"]
            and c["outputs"] == [article["output"]]
            and c["select"]["ids"] == [fact["id"]]
            and c["select"]["where"]["year"] == fact["year"]
        ):
            raise AssertionError("inconsistent generated binding")
    plan = {
        "schema": "reckonlint/1",
        "project": "generated-claims",
        "before": {"sales": dict(source, rows=old)},
        "after": {"sales": dict(source, rows=new, version="02")},
        "claims": rules,
    }
    stats = dict(
        input_articles=n,
        emitted_rules=len(rules),
        rule_bytes=len(json.dumps(rules, separators=(",", ":")).encode()),
        generation_s=round(duration, 7),
        human_time_measured=False,
        expected_edits=(n + 99) // 100,
    )
    return plan, stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--articles", type=int, default=100)
    a = parser.parse_args()
    p, stats = trial(a.articles)
    print(json.dumps(p, ensure_ascii=False))
    print(json.dumps(stats), file=sys.stderr)
