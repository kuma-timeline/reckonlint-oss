"""Reusable, invented paired fixtures. Each label is a hand-specified expected outcome.

No real registration, currency or investment data is represented.
"""

from copy import deepcopy

SAME = "unchanged"
RESULT = "result_changed"
SCOPE = "scope_or_definition_changed"
SET = "set_membership_changed"
UNKNOWN = "incomplete_or_unknown"
HOLD = "review_required"
DOWN = "source_unavailable"


def table(rows, version="1", **changes):
    s = dict(
        version=version,
        state="available",
        captured_at="2026-01-01T00:00:00Z",
        published_at="2025-12-31",
        schema_id="synthetic/1",
        origin="fixture-a",
        extractor={"id": "example", "version": "1"},
        rights={"reuse": "permitted", "basis": "synthetic", "attribution": "ReckonLint contributors"},
        scope=dict(
            period="2025",
            unit="vehicles",
            region="A",
            population="all included makers",
            definition="registrations",
            footnote="domestic only",
            exception="none",
            exclusion="exports",
            grouping="as filed",
        ),
        completeness="complete",
        evidence="All rows from this fictional release.",
        rows=deepcopy(rows),
    )
    s.update(changes)
    if s["state"] not in ("available", "partial"):
        s.pop("rows", None)
    return s


def rows(*pairs):
    return [dict(id=k, value=str(v)) for k, v in pairs]


def pair(old, new, op="sum", *, before=None, after=None, scope=None, rule=None, project="tests"):
    select = {"source": "s"}
    a = table(old, **(before or {}))
    b = table(new, "2", **(after or {}))
    if scope:
        b["scope"].update(scope)
    c = {"id": "sample", "op": op, "select": select, "outputs": ["guide.md#overview"]}
    c.update(rule or {})
    return {
        "schema": "reckonlint/1",
        "project": project,
        "before": {"s": a},
        "after": {"s": b},
        "claims": [c],
    }


def annotated(*args, **kwargs):
    p = pair(*args, **kwargs)
    for side in ("before", "after"):
        s = p[side]["s"]
        s["scope"].update(unit="USD million", footnote="実行済のみ", definition="reported investment")
    return p


def suite():
    a = rows(("J", 12000))
    b = rows(("J", 12000), ("C", 9000))
    rank = dict(target="J", ties="competition", expected={"rank": 1, "ties": 1})
    one = {"rank": 1, "ties": 1}
    two = {"rank": 2, "ties": 1}
    yield "overtake", pair(a, a + rows(("D", 15000)), "rank", rule=rank), RESULT, one, two
    yield "zero", pair([], rows(("D", 1)), "absent"), RESULT, True, False
    yield (
        "uncertified",
        pair([], [], "absent", after={"completeness": "unknown"}),
        UNKNOWN,
        True,
        None,
    )
    cap = rows(("A", 500))
    for label, key, v in [
        ("note", "footnote", "含尚未批准的第二期"),
        ("unit", "unit", "USD thousand"),
        ("period", "period", "2026"),
    ]:
        p = annotated(cap, cap, "value")
        p["after"]["s"]["scope"][key] = v
        yield label, p, SCOPE, "500", "500"
    fixed = [dict(x, year="2025") for x in b]
    added = dict(id="D", year="2026", value="15000")
    yield (
        "other-year",
        pair(
            fixed,
            fixed + [added],
            "rank",
            rule={**rank, "select": {"source": "s", "where": {"year": "2025"}}},
        ),
        SAME,
        one,
        one,
    )
    rate = dict(select=dict(source="s", ids=["N"]), denominator=dict(source="s", ids=["D"]))

    def nd(x, y):
        return rows(("N", x), ("D", y))

    yield "correction", pair(nd(10, 100), nd(20, 100), "ratio", rule=rate), RESULT, "1/10", "1/5"
    yield "deletion", pair(b, a), RESULT, "21000", "12000"
    yield (
        "tied",
        pair(b, a + rows(("C", 12000)), "rank", rule=rank),
        RESULT,
        one,
        {"rank": 1, "ties": 2},
    )
    yield "duplicate", pair(a, a + rows(("J", 14000))), UNKNOWN, "12000", None
    group = rows(("parent", 100), ("affiliate", 5))
    yield "grouping", pair(group, group, scope={"grouping": "reassigned v2"}), SCOPE, "105", "105"
    yield "reordered", pair(b, b[::-1]), SAME, "21000", "21000"
    yield "withdrawal", pair(a, [], "value", after={"state": "withdrawn"}), HOLD, "12000", None
    yield "outage", pair(a, [], "value", after={"state": "unavailable"}), DOWN, "12000", None
    yield (
        "threshold",
        pair(nd(9, 100), nd(11, 100), "threshold", rule={**rate, "limit": "0.1", "cmp": ">="}),
        RESULT,
        False,
        True,
    )
    yield "zero-divisor", pair(nd(10, 100), nd(0, 0), "ratio", rule=rate), UNKNOWN, "1/10", None
    yield "bad-number", pair(rows(("A", 100)), rows(("A", "unknown"))), UNKNOWN, "100", None
    yield "same-total", pair(b, a + rows(("Q", 9000))), SET, "21000", "21000"
    yield "certified-empty", pair([], [], "count"), SAME, "0", "0"
    yield "stale-claim", pair(a, a, "value", rule={"expected": "11500"}), HOLD, "12000", "12000"
    txt = rows(("term", "Only operating units qualify."))
    p = pair(cap, cap, "value", rule={"requires": [{"source": "terms", "ids": ["term"]}]})
    p["before"]["terms"] = table(txt)
    p["after"]["terms"] = table(rows(("term", "包含筹建中的工厂。")), "2")
    yield "remote-definition", p, SCOPE, "500", "500"
    yield (
        "decimal",
        pair(rows(("p", 0.1), ("q", 0.2)), rows(("p", "0.10"), ("q", "0.200"))),
        SAME,
        "3/10",
        "3/10",
    )
    yield (
        "word",
        pair(rows(("name", "対象外")), rows(("name", "対象")), "text"),
        RESULT,
        "対象外",
        "対象",
    )
    yield "mean", pair(a, b, "mean"), RESULT, "12000", "10500"
    yield (
        "negative",
        pair(rows(("a", -200), ("b", -20)), rows(("a", -101), ("b", -20)), "min"),
        RESULT,
        "-200",
        "-101",
    )
    yield "maximum", pair(a, b, "max"), SET, "12000", "12000"
    yield "new-schema", pair(a, a, after={"schema_id": "synthetic/2"}), SCOPE, "12000", "12000"
    missing = pair([], [], "absent")
    del missing["after"]["s"]["evidence"]
    yield "no-proof", missing, UNKNOWN, True, None
    yield (
        "dense",
        pair(
            rows(("J", 1), ("A", 2), ("B", 2)),
            rows(("J", 1), ("A", 2), ("B", 3)),
            "rank",
            rule={"target": "J", "ties": "dense"},
        ),
        RESULT,
        two,
        {"rank": 3, "ties": 1},
    )
