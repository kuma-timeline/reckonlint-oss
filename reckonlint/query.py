"""Ordered source views and exact change detection. Patches replace entire rows."""

from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass
from fractions import Fraction
from itertools import islice

from .contract import META, dump, formula, numeric, parse, require, rule_for, selectors


@dataclass(slots=True)
class Record:
    key: str
    body: str | None
    address: str
    ds: str
    duplicate: bool = False

    @property
    def row(self):
        return parse(self.body) if self.body is not None else {}

    def payload(self):
        return self.duplicate, self.body


def patch(m, side, sid):
    return side == "after" and m["after"][sid].get("format") == "patch"


def dataset_key(db, ds):
    """Map the portable identity to a workspace-local index key."""
    row = db.execute("SELECT iid FROM dataset WHERE id=?", (ds,)).fetchone()
    require(row is not None, "dataset absent from workspace")
    return row[0]


def one(db, ds, k):
    if not ds:
        return None
    rows = db.execute(
        "SELECT body,address FROM fact WHERE ds=? AND k=? ORDER BY seq LIMIT 2",
        (dataset_key(db, ds), k),
    ).fetchall()
    if rows:
        return Record(k, rows[0][0], rows[0][1], ds, len(rows) > 1)
    return None


def get(db, m, side, sid, k):
    r = one(db, m[side][sid].get("ds"), k)
    if r is None and patch(m, side, sid):
        r = one(db, m["before"][sid]["ds"], k)
    return r if r is not None and r.body is not None else None


def scan(db, s, *, start="", sel=None, exclude=None):
    ds = s.get("ds")
    if not ds:
        return
    if sel and sel.get("ids"):
        for key in sorted(sel["ids"]):
            if key > start and not (exclude and one(db, exclude, key)):
                r = one(db, ds, key)
                if r is not None:
                    yield r
        return
    q = "SELECT f.k,f.body,f.address FROM fact f WHERE f.ds=? AND f.k>?"
    local = dataset_key(db, ds)
    args = [local, start]
    if sel:
        indexed = set(s.get("index", [])) & sel.get("where", {}).keys()
        if indexed:
            # Include the sentinel for unknown dimensions. Only the final match
            # can prove that this row is outside the selector.
            field = sorted(indexed)[0]
            q += " AND f.k IN (SELECT k FROM tag WHERE ds=? AND field=? AND v IN (?,''))"
            args.extend((local, field, sel["where"][field]))
    if exclude:
        q += " AND NOT EXISTS (SELECT 1 FROM fact x WHERE x.ds=? AND x.k=f.k)"
        args.append(dataset_key(db, exclude))
    cur = db.execute(q + " ORDER BY f.k,f.seq", args)
    for k, group in itertools.groupby(cur, lambda r: r[0]):
        r = next(group)
        another = next(group, None)  # noqa: B031 - consume a second entry, never restart the group
        yield Record(k, r[1], r[2], ds, another is not None)


def view(db, m, side, sid, *, sel=None, start=""):
    s = m[side][sid]
    stream = scan(db, s, sel=sel, start=start)
    if patch(m, side, sid):
        stream = heapq.merge(
            scan(db, m["before"][sid], sel=sel, start=start, exclude=s["ds"]),
            stream,
            key=lambda r: r.key,
        )
    for r in stream:
        if r.body is not None:
            yield r


def match(data, sel):
    unknown = False
    for field, value in sel.get("where", {}).items():
        actual = data.get(field)
        if actual is None or not actual.strip():
            unknown = True
        elif actual != value:
            return False
    return None if unknown else True


def matches(db, m, side, sel, *, indexed=True):
    sid = sel["source"]
    ids = set(sel.get("ids", ()))
    for rec in view(db, m, side, sid, sel=sel if indexed else None):
        if ids and rec.key not in ids:
            continue
        row = rec.row
        hit = match(row, sel)
        if hit is False and not rec.duplicate:
            continue
        if rec.duplicate:
            # An ambiguous key is unknown for every selector it might enter,
            # even if only the *second* occurrence matches.
            possible = any(
                match(parse(raw), sel) is not False
                for (raw,) in db.execute(
                    "SELECT body FROM fact WHERE ds=? AND k=?", (dataset_key(db, rec.ds), rec.key)
                )
            )
            if not possible:
                continue
            hit = None
        yield rec, row, hit


def changes(db, m, sid, start):
    a, b = m["before"][sid], m["after"][sid]
    if not a.get("ds") or not b.get("ds") or a["ds"] == b["ds"]:
        return
    if patch(m, "after", sid):
        for new in scan(db, b, start=start):
            old = one(db, a["ds"], new.key)
            if new.body is None:
                require(old is not None, "patch deletes nonexistent key")
                new = None
            yield old, new
        return
    left = scan(db, a, start=start)
    right = scan(db, b, start=start)
    x, y = next(left, None), next(right, None)
    while x or y:
        if y is None or (x and x.key < y.key):
            yield x, None
            x = next(left, None)
        elif x is None or y.key < x.key:
            yield None, y
            y = next(right, None)
        else:
            yield x, y
            x, y = next(left, None), next(right, None)


def detect(db, m, job, sid, budget):
    pos, done = db.execute(
        "SELECT cursor,done FROM mark WHERE job=? AND source=?", (job, sid)
    ).fetchone()
    if done:
        return
    budget.guard()
    batch = []
    tag_batch = []
    index = set(m["before"][sid].get("index", [])) & set(m["after"][sid].get("index", []))

    def flush(done):
        db.executemany("INSERT OR IGNORE INTO delta_tag VALUES(?,?,?,?,?)", tag_batch)
        tag_batch.clear()
        db.executemany("INSERT INTO delta VALUES(?,?,?,?)", batch)
        batch.clear()
        db.execute("UPDATE mark SET cursor=?,done=? WHERE job=? AND source=?", (pos, done, job, sid))
        budget.commit(db, job)

    for i, (old, new) in enumerate(changes(db, m, sid, pos), 1):
        pos = (old or new).key
        if not old:
            kind = "added"
        elif not new:
            kind = "removed"
        elif new.duplicate or old.duplicate:
            kind = "ambiguous"
        elif old.body == new.body:
            kind = None
        else:
            kind = "edited"
        if kind:
            batch.append((job, sid, pos, kind))
            if index:
                for rec in (old, new):
                    if rec is None:
                        continue
                    data = rec.row
                    for field in index:
                        value = data.get(field)
                        v = value if not rec.duplicate and value and value.strip() else ""
                        tag_batch.append((job, sid, field, v, pos))
        if i % budget.batch == 0:
            flush(0)
            budget.guard()
    flush(1)


def signature(s):
    return {
        k: s.get(k)
        for k in (
            "scope",
            "schema_id",
            "key",
            "columns",
            "extractor",
            "origin",
            "url",
            "pointer",
            "mapping",
        )
    }


def context(s):
    return {
        **signature(s),
        "state": s["state"],
        "completeness": s["completeness"],
        "certified": bool(s.get("evidence")),
    }


def candidates(db, m, job, sel):
    """An indexed join also bounds witness extraction for large diffs."""
    sid = sel["source"]
    a, b = m["before"][sid], m["after"][sid]
    ids = sel.get("ids")
    sql = "SELECT k,kind FROM delta WHERE job=? AND source=?"
    args = [job, sid]
    if ids:
        sql += " AND k IN (SELECT value FROM json_each(?))"
        args.append(dump(ids))
    else:
        common = set(a.get("index", [])) & set(b.get("index", [])) & sel.get("where", {}).keys()
        if common:
            field = sorted(common)[0]
            sql += " AND k IN (SELECT k FROM delta_tag WHERE job=? AND source=? AND field=? AND v IN (?, ''))"
            args.extend([job, sid, field, sel["where"][field]])
    return db.execute(sql + " ORDER BY k", args)


def touched(db, m, job, c):
    """An empty old set has dependencies too. Evaluate the predicate on both sides."""
    if formula(rule_for(c, "before")) != formula(c):
        return True
    for _, sel in selectors(c):
        sid = sel["source"]
        if context(m["before"][sid]) != context(m["after"][sid]):
            return True
        for key, _ in candidates(db, m, job, sel):
            if not sel.get("where"):
                return True
            for side in ("before", "after"):
                r = get(db, m, side, sid, key)
                if r and (r.duplicate or match(r.row, sel) is not False):
                    return True
    return False


def explain_change(db, m, job, c):
    """Stream all pertinent raw deltas (including a row moving across the filter)."""
    before = dict(selectors(rule_for(c, "before")))
    for role, sel in selectors(c):
        sid = sel["source"]
        same = sel == before[role]
        for key, kind in candidates(db, m, job, sel if same else {"source": sid}):
            out = {"role": role, "source": sid, "key": key, "kind": kind}
            relevant = False
            for side in ("before", "after"):
                rec = get(db, m, side, sid, key)
                if rec:
                    chosen = before[role] if side == "before" else sel
                    if "ids" in chosen and key not in chosen["ids"]:
                        hit = False
                    else:
                        hit = None if rec.duplicate else match(rec.row, chosen)
                    relevant |= hit is not False
                    out[side] = {
                        "in_scope": hit,
                        "location": rec.address,
                        "ambiguous": rec.duplicate,
                        "row": rec.row,
                    }
            if relevant:
                yield out


def condition_edits(db, m, job, c, a, b):
    """Look for condition changes among *continuing* members of a changing set."""
    before = dict(selectors(rule_for(c, "before")))
    for role, sel in selectors(c):
        if before[role] != sel:
            continue
        x = a["groups"][role]
        y = b["groups"][role]
        if x.get("members") == y.get("members") or not (x.get("overrides") or y.get("overrides")):
            continue
        for k, kind in candidates(db, m, job, sel):
            if kind != "edited":
                continue
            old = get(db, m, "before", sel["source"], k).row
            new = get(db, m, "after", sel["source"], k).row
            if match(old, sel) and match(new, sel) and any(old.get(f) != new.get(f) for f in META):
                yield role
                break


def priority_changes(db, m, job, row, limit):
    """Prefer rank crossings over a sample of unrelated edits to other values.

    This is a bounded preview. The underlying trace is always available in full.
    """
    c = row["rule"]
    stream = explain_change(db, m, job, c)
    a = row["before"]["groups"]["main"].get("target_value")
    b = row["after"]["groups"]["main"].get("target_value")
    if not a or a != b or not row["requires_review"]:
        first = list(islice(stream, limit + 1))
        return first[:limit], len(first) > limit
    target = Fraction(a)

    def side(item, key):
        obs = item.get(key)
        if not obs or obs["in_scope"] is not True:
            return "outside"
        v = numeric(obs["row"].get("value"))
        return (
            "unknown" if v is None else "above" if v > target else "below" if v < target else "tied"
        )

    best = []
    other = []
    seen = 0
    for item in stream:
        seen += 1
        if item["role"] == "main":
            old = side(item, "before")
            new = side(item, "after")
            if old != new and {old, new} & {"above", "tied"}:
                item["vs_target"] = [old, new]
                best.append(item)
                if len(best) > limit:
                    break
                continue
        if len(other) < limit:
            other.append(item)
    chosen = (best or other)[:limit]
    return chosen, seen > len(chosen)
