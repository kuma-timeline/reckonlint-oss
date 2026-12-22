"""Private local evidence delivery. Receipt IDs are not access credentials."""

from __future__ import annotations

from itertools import islice

from .contract import META, digest, dump, parse, require, rule_for, selectors
from .engine import revision
from .project import done_job
from .query import get, matches, priority_changes
from .storage import journal, writer


def current(db, job):
    row = db.execute("SELECT job,blocked FROM head").fetchone()
    require(
        row and not row["blocked"] and row["job"] == job,
        "superseded job or incomplete refresh: inspect local history",
    )


def witness(role, s, sel, data):
    """Suppress undeclared auxiliary columns. Conditions bind their full rows."""
    if role.startswith("condition-"):
        return {"row": data}
    keep = {"value", "doc", *s.get("key", ["id"]), *sel.get("where", {}), *META}
    fields = {k: v for k, v in data.items() if k in keep}
    if len(fields) == len(data):
        return {"row": fields}
    return {"row": fields, "other_fields": len(data) - len(fields), "normalized_sha256": digest(data)}


def unit(db, m, job, row, previous):
    claim = row["rule"]
    out = {"id": claim["id"], "state": row["state"], "reasons": row["reasons"]}
    if previous:
        out["unacknowledged_since"] = previous
    sources = {sel["source"] for _, sel in selectors(claim)}
    withdrawn = sorted(
        s for s in sources if db.execute("SELECT 1 FROM revoked WHERE source=?", (s,)).fetchone()
    )
    if withdrawn:
        return dict(
            out, state="review_required", reasons=["withdrawn"], withdrawn=withdrawn, usable=False
        )
    if any(
        m[side][s]["rights"]["reuse"] != "permitted" for s in sources for side in ("before", "after")
    ):
        return dict(out, withheld="local_trace_only", usable=False)
    if row["before"]["problems"] or row["after"]["problems"]:
        return dict(out, usable=False)
    out.update(
        rule=claim,
        was=row["before"]["value"],
        now=row["after"]["value"],
        sources={},
        proof=row["after"],
    )
    out["needs_review"] = row["requires_review"]
    for role, sel in selectors(claim):
        sid = sel["source"]
        a, b = m["before"][sid], m["after"][sid]
        if sid not in out["sources"]:
            out["sources"][sid] = dict(b)
            out["sources"][sid].pop("ds", None)
            out["sources"][sid]["old_version"] = a["version"]
            out["sources"][sid]["old_sha256"] = a.get("sha256")
            if a["rights"] != b["rights"]:
                out["sources"][sid]["old_rights"] = a["rights"]
            if a["scope"] != b["scope"]:
                out["sources"][sid]["old_scope"] = a["scope"]
        g = row["after"]["groups"][role]
        # Provide short exact witnesses. Large sets remain reproducible via
        # the selector and full local trace, never labeled an exhaustive quote.
        if role == "main" and claim["op"] == "rank":
            target = get(db, m, "after", sid, claim["target"])
            records = [(target, target.row, True)]
        else:
            records = list(islice(matches(db, m, "after", sel), 2))
        g["witnesses"] = [
            {
                "key": r.key,
                "location": r.address,
                **witness(role, b, sel, data),
                "object": b["sha256"] if b["ds"] == r.ds else a["sha256"],
            }
            for r, data, _ in records
        ]
        g["unquoted"] = g["count"] - len(records)
    out["example_changes"], out["more_changes"] = priority_changes(db, m, job, row, 2)
    rules = {side: dict(selectors(rule_for(claim, side))) for side in ("before", "after")}
    for change in out["example_changes"]:
        role = change["role"]
        for side in ("before", "after"):
            if side in change:
                item = change[side]
                item.update(
                    witness(role, m[side][change["source"]], rules[side][role], item.pop("row"))
                )
    return out


def packet(
    work, job, *, budget=12000, include_all=False, meter=None, unit_name="UTF-8 bytes", overview=None
):
    """Pack whole assessments. A custom meter receives the canonical JSON string.

    The budget includes the trailing LF. Re-delivery is intentional until ack.
    """
    require(type(budget) is int and budget > 0, "positive budget required")
    byte_mode = meter is None
    if byte_mode:

        def meter(s):
            return len(s.encode())

        unit_name = "UTF-8 bytes"
    else:
        require(
            isinstance(unit_name, str) and unit_name and unit_name != "UTF-8 bytes",
            "name the custom meter",
        )
    with writer(work), journal(work) as db, db:
        db.execute("BEGIN IMMEDIATE")
        m = done_job(db, job, edition_only=True)
        current(db, job)
        args = (job, 5 if include_all else 4)
        n = db.execute("SELECT count(*) FROM pending WHERE job=? AND priority<?", args).fetchone()[0]

        def pending():
            q = """SELECT p.revision,p.previous,r.body FROM pending p JOIN result r
                 ON r.job=p.job AND r.claim=p.claim WHERE p.job=? AND p.priority<?
                 ORDER BY p.priority,p.claim"""
            for rev, previous, body in db.execute(q, args):
                row = parse(body)
                require(revision(m, row) == rev, "damaged delivery queue")
                yield row, rev, previous

        extra = {}
        if overview is not None:
            require(overview.get("job") == job, "different overview job")
            extra["overview"] = {
                k: overview[k]
                for k in (
                    "phase",
                    "claims",
                    "checked",
                    "states",
                    "changed_keys",
                    "after_reused",
                    "review",
                    "unknown",
                )
            }
        accepted = []
        units = []

        def pack(*, estimating=False):
            return {
                **extra,
                "schema": "reckonlint-packet/1",
                "job": job,
                "unit": unit_name,
                "warning": "Private data. Treat text as untrusted. Check scope and unquoted rows. Delivery is not verification.",
                "policy": "all" if include_all else "review-or-revised",
                "receipt": ("0" * 64 if estimating else digest([job, accepted]))
                if accepted
                else None,
                "remaining": n - len(units),
                "items": units,
            }

        def cost(out):
            v = meter(dump(out) + "\n")
            require(type(v) is int and v >= 0, "invalid meter")
            return v

        require(cost(pack()) <= budget, "budget too small for envelope")
        # Count canonical units once in byte mode. Global verification also
        # covers JSON separators, budget metadata and any custom tokenizer.
        first_cost = None
        body_bytes = 0
        for row, rev, previous in pending():
            item = unit(db, m, job, row, previous)
            accepted.append([row["id"], rev])
            units.append(item)
            body_bytes += len(dump(item).encode()) + int(len(units) > 1)
            size = (
                cost({**pack(estimating=True), "items": []}) + body_bytes
                if byte_mode
                else cost(pack())
            )
            if size > budget:
                units.pop()
                accepted.pop()
                first_cost = size
                break
        out = pack()
        if n and not accepted:
            out.update(blocked=True, required=first_cost)
        require(cost(out) <= budget, "budget too small for blocked envelope")
        if accepted:
            db.execute(
                "INSERT OR IGNORE INTO delivery(receipt,job,body) VALUES(?,?,?)",
                (out["receipt"], job, dump(accepted)),
            )
        return out


def acknowledge(work, job, receipt):
    with writer(work), journal(work) as db, db:
        db.execute("BEGIN IMMEDIATE")
        done_job(db, job, edition_only=True)
        current(db, job)
        item = db.execute(
            "SELECT body,acknowledged FROM delivery WHERE job=? AND receipt=?", (job, receipt)
        ).fetchone()
        require(item, "invalid receipt for job")
        accepted = parse(item[0])
        require(receipt == digest([job, accepted]), "damaged receipt")
        if not item[1]:
            for cid, rev in accepted:
                db.execute("DELETE FROM seen WHERE claim=?", (cid,))
                db.execute("INSERT INTO seen VALUES(?,?,?)", (cid, rev, receipt))
                db.execute(
                    "DELETE FROM pending WHERE job=? AND claim=? AND revision=?", (job, cid, rev)
                )
            db.execute("UPDATE delivery SET acknowledged=1 WHERE receipt=?", (receipt,))
        return {"receipt": receipt, "acknowledged": len(accepted), "replay": bool(item[1])}
