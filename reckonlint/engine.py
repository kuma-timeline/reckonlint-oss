"""Evaluate typed, declared assertions. A match is a scoped observation, never publication approval."""

from __future__ import annotations

import hashlib
import operator
from fractions import Fraction

from .contract import META, digest, dump, formula, numeric, rational, rule_for, selectors
from .query import get, match, matches, patch, signature

COMPARE = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
}


def usable(s):
    problems = []
    if s["state"] != "available":
        problems.append(s["state"])
    if s["completeness"] != "complete" or not s.get("evidence"):
        problems.append("population_not_certified")
    if set(META) - s["scope"].keys():
        problems.append("scope_not_declared")
    return problems


def cache_key(m, side, c):
    c = rule_for(c, side)
    refs = {}
    for _, sel in selectors(c):
        sid = sel["source"]
        refs[sid] = [m[side][sid], m["before"][sid] if patch(m, side, sid) else None]
    return digest(["eval/1", formula(c), refs])


def addhash(state, obj):
    state.update(dump(obj).encode())
    state.update(b"\n")


def fold(db, m, side, role, sel, c, *, indexed=True):
    sid = sel["source"]
    spec = m[side][sid]
    op = (
        "condition"
        if role.startswith("condition-")
        else ("sum" if role == "denominator" else c["op"])
    )
    issues = set(usable(spec))
    group = {"source": sid, "scope": digest(signature(spec)), "problems": []}
    if not spec.get("ds"):
        group["problems"] = sorted(issues)
        return group, None
    keys = hashlib.sha256()
    values = hashlib.sha256()
    scopes = hashlib.sha256()
    total = 0
    lower = upper = None
    text = None
    n = 0
    target = None
    dense = False
    above = tied = 0
    if op == "rank":
        r = get(db, m, side, sid, c["target"])
        if (
            r
            and not r.duplicate
            and match(r.row, sel) is True
            and ("ids" not in sel or r.key in sel["ids"])
        ):
            target = numeric(r.row.get("value"))
        if target is None:
            issues.add("rank_target_missing_or_invalid")
        dense = c["ties"] == "dense"
        if dense:
            db.execute("CREATE TEMP TABLE IF NOT EXISTS levels(v TEXT PRIMARY KEY) WITHOUT ROWID")
            db.execute("DELETE FROM levels")
    invalid = []
    for rec, row, hit in matches(db, m, side, sel, indexed=indexed):
        n += 1
        addhash(keys, rec.key)
        overrides = {k: row[k] for k in META if k in row}
        if overrides:
            group["overrides"] = True
        addhash(scopes, [rec.key, overrides])
        problem = None
        if rec.duplicate:
            problem = "duplicate_key"
        elif hit is None:
            problem = "missing_dimension"
        elif any(not v or not v.strip() for v in overrides.values()):
            problem = "missing_condition"
        value = row.get("value")
        if op in ("text", "condition"):
            if not value or not value.strip():
                problem = problem or "missing_text"
            text = value
            addhash(values, [rec.key, row if op == "condition" else value])
        elif op not in ("count", "absent"):
            v = numeric(value)
            if v is None:
                problem = problem or "invalid_number"
            else:
                if "unit" in row and row["unit"] != spec["scope"].get("unit"):
                    problem = problem or "inconsistent_unit"
                total += v
                if op == "min":
                    lower = v if lower is None else min(v, lower)
                if op == "max":
                    upper = v if upper is None else max(v, upper)
                addhash(values, [rec.key, rational(v)])
                if op == "rank" and target is not None:
                    tied += int(v == target)
                    if v > target:
                        above += 1
                        if dense:
                            db.execute("INSERT OR IGNORE INTO levels VALUES(?)", (rational(v),))
        if problem:
            issues.add(problem)
            if len(invalid) < 3:
                invalid.append(rec.key)
    group.update(
        count=n, members=keys.hexdigest(), values=values.hexdigest(), conditions=scopes.hexdigest()
    )
    if invalid:
        group["sample_problem_keys"] = invalid
    if op == "rank" and "expected_size" in c and n != c["expected_size"]:
        issues.add("population_size_mismatch")
    if not n and op not in ("count", "absent"):
        issues.add("empty_selection")
    if op in ("text", "value") and n != 1:
        issues.add("expected_one_record")
    if op in ("condition",) and "ids" in sel and n != len(sel["ids"]):
        issues.add("missing_dependency")
    group["problems"] = sorted(issues)
    if issues:
        return group, None
    if op == "text":
        return group, text
    if op == "condition":
        return group, True
    if op == "count":
        return group, Fraction(n)
    if op == "absent":
        return group, n == 0
    if op == "rank":
        if dense:
            above = db.execute("SELECT count(*) FROM levels").fetchone()[0]
        group["target_value"] = rational(target)
        return group, {"rank": above + 1, "ties": tied}
    if op == "mean":
        return group, Fraction(total, n)
    if op == "min":
        return group, Fraction(lower)
    if op == "max":
        return group, Fraction(upper)
    # Preserve exact division for ratios even when all terms were integers.
    return group, Fraction(total)


def evaluate(db, m, side, c, *, indexed=True):
    c = rule_for(c, side)
    groups = {}
    numbers = {}
    issues = []
    for role, sel in selectors(c):
        group, value = fold(db, m, side, role, sel, c, indexed=indexed)
        groups[role] = group
        numbers[role] = value
        issues.extend(f"{role}:{reason}" for reason in group["problems"])
    out = {"value": None, "groups": groups, "problems": issues}
    if issues:
        return out
    q = numbers["main"]
    if "denominator" in numbers:
        d = numbers["denominator"]
        if d == 0:
            issues.append("denominator:zero")
            return out
        out["operands"] = [rational(q), rational(d)]
        q /= d
    if c["op"] == "threshold":
        out["measured"] = rational(q)
        q = COMPARE[c["cmp"]](q, numeric(c["limit"]))
    out["value"] = rational(q) if isinstance(q, Fraction) else q
    return out


def classify(c, before, after, condition_roles=()):
    flags = []
    if formula(rule_for(c, "before")) != formula(c):
        flags.append("calculation:rule")
    for role, _ in selectors(c):
        a = before["groups"][role]
        b = after["groups"][role]
        if a["scope"] != b["scope"]:
            flags.append(f"{role}:scope")
        if "members" in a and "members" in b:
            if a["members"] != b["members"]:
                flags.append(f"{role}:members")
            elif a["conditions"] != b["conditions"]:
                flags.append(f"{role}:conditions")
            if role in condition_roles:
                flags.append(f"{role}:conditions")
            if a["values"] != b["values"]:
                flags.append(f"{role}:inputs")
    problems = [f"after:{p}" for p in after["problems"]] + [f"before:{p}" for p in before["problems"]]
    if not problems and before["value"] != after["value"]:
        flags.append("calculation:result")
    if "expected" in c:
        for name, e in [("before", before), ("after", after)]:
            if not e["problems"] and c["expected"] != e["value"]:
                flags.append(f"{name}:expected_mismatch")
    if any(p.endswith((":withdrawn", ":superseded")) for p in problems):
        state = "review_required"
    elif any(p.endswith(":unavailable") for p in problems):
        state = "source_unavailable"
    elif problems:
        state = "incomplete_or_unknown"
    elif "calculation:rule" in flags or any(
        f.endswith((":scope", ":conditions")) or f.startswith("condition-") for f in flags
    ):
        state = "scope_or_definition_changed"
    elif "calculation:result" in flags:
        state = "result_changed"
    elif any(f.endswith(":members") for f in flags):
        state = "set_membership_changed"
    elif any(f.endswith(":expected_mismatch") for f in flags):
        state = "review_required"
    else:
        state = "unchanged"
    return {
        "id": c["id"],
        "state": state,
        "reasons": problems + flags,
        "before": before,
        "after": after,
        "rule": c,
        "requires_review": state != "unchanged",
    }


def revision(m, result):
    """An unrelated new edition need not resend an acknowledged assessment."""
    policy = {
        sel["source"]: [m[side][sel["source"]]["rights"] for side in ("before", "after")]
        for _, sel in selectors(result["rule"])
    }
    return digest([result["rule"], result["after"], policy])


def enqueue(db, m, job, result):
    """Keep a durable, ordered queue. Repeated small reads need not rescan all results."""
    cid = result["id"]
    rev = revision(m, result)
    seen = db.execute("SELECT revision,receipt FROM seen WHERE claim=?", (cid,)).fetchone()
    older = db.execute(
        """SELECT p.job,p.previous FROM pending p JOIN job j ON p.job=j.parent
        WHERE j.id=? AND p.claim=? AND p.priority<4""",
        (job, cid),
    ).fetchone()
    if seen and seen[0] == rev and not older:
        # Identical current evidence can still have a *new* review reason,
        # e.g. a corrected prior edition. A pending reversal must be offered
        # even when the new value returns to the last acknowledged one.
        if not result["requires_review"]:
            return
        prior = db.execute(
            """SELECT r.body FROM delivery d JOIN result r ON d.job=r.job
               WHERE d.receipt=? AND d.acknowledged=1 AND r.claim=?""",
            (seen[1], cid),
        ).fetchone()
        if prior and prior[0] == dump(result):
            return
    previous = (older["previous"] or older["job"]) if older else None
    level = {"review_required": 0, "source_unavailable": 1, "incomplete_or_unknown": 2}.get(
        result["state"], 3
    )
    if not seen and not older and not result["requires_review"]:
        level = 4
    db.execute("INSERT INTO pending VALUES(?,?,?,?,?)", (job, level, cid, rev, previous))
