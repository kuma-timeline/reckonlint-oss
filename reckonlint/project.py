"""Public entry points. Each work directory belongs to one trusted local project."""

from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

from .contract import STATES, Paused, digest, dump, parse, require, rule_for, selectors
from .engine import cache_key, classify, enqueue, evaluate
from .query import condition_edits, detect, explain_change, matches, touched
from .storage import (
    Budget,
    filehash,
    ingest,
    journal,
    load_edition,
    load_job,
    object_path,
    stage,
    validate_cached_csv,
    writer,
)


def done_job(db, job, *, edition_only=False):
    state, m = load_edition(db, job) if edition_only else load_job(db, job)
    require(state["state"] == "done", "job has not completed")
    return m


def sql_count(db, sql, args=()):
    return db.execute(sql, args).fetchone()[0]


def summary(db, job):
    row, m = load_edition(db, job)
    states = {}
    for s, n in db.execute(
        "SELECT json_extract(body,'$.state') s,count(*) FROM result WHERE job=? GROUP BY s", (job,)
    ):
        states[s] = n
    counts = {}
    for side in ("before", "after"):
        for sid, s in m[side].items():
            if "ds" not in s:
                continue
            item = db.execute("SELECT n,docs,done FROM dataset WHERE id=?", (s["ds"],)).fetchone()
            counts[side + "/" + sid] = {
                "records": item[0],
                "bundled_documents": item[1],
                "complete_read": bool(item[2]),
                "bytes": s["size"],
                "sha256": s["sha256"],
            }
    reuse = sql_count(db, "SELECT count(*) FROM result WHERE job=? AND reused=1", (job,))
    n = sum(states.values())
    require(all(k in STATES for k in states), "invalid assessment state")
    if row["state"] == "done":
        require(n == row["n"], "incomplete assessment journal")
    unverified = sum(states.get(x, 0) for x in ("source_unavailable", "incomplete_or_unknown"))
    current = bool(db.execute("SELECT 1 FROM head WHERE job=? AND blocked=0", (job,)).fetchone())
    pending = sql_count(db, "SELECT count(*) FROM pending WHERE job=? AND priority<4", (job,))
    return {
        "current": current,
        "pending": pending,
        "schema": "reckonlint-report/1",
        "job": job,
        "project": m["project"],
        "phase": row["state"],
        "mode": "full" if row["full"] else "incremental",
        "batches": row["batches"],
        "claims": row["n"],
        "checked": n,
        "evaluations": row["selected"],
        "after_reused": reuse,
        "after_evaluated": n - reuse,
        "changed_keys": sql_count(db, "SELECT count(*) FROM delta WHERE job=?", (job,)),
        "states": states,
        "review": n - states.get("unchanged", 0),
        "unknown": unverified,
        "inputs": counts,
    }


def result_rows(db, job, *, only=None, changes=False):
    q = "SELECT body FROM result WHERE job=?"
    args = [job]
    if only:
        q += " AND claim=?"
        args.append(only)
    if changes:
        q += " AND json_extract(body,'$.state')<>'unchanged'"
    q += " ORDER BY claim"
    for (body,) in db.execute(q, args):
        yield parse(body)


def find_result(db, job, claim):
    row = next(result_rows(db, job, only=claim), None)
    require(row is not None, "unknown claim")
    return row


def evaluate_one(db, m, c, job, full):
    calls = 0

    def calc(side):
        nonlocal calls
        calls += 1
        return evaluate(db, m, side, c)

    if full:
        a, b = calc("before"), calc("after")
        reuse = False
    else:
        key = cache_key(m, "before", c)
        old = db.execute("SELECT evaluation FROM cache WHERE signature=?", (key,)).fetchone()
        a = parse(old[0]) if old else calc("before")
        if not old:
            db.execute("INSERT INTO cache VALUES(?,?)", (key, dump(a)))
        reuse = not touched(db, m, job, c)
        b = a if reuse else calc("after")
        db.execute("INSERT OR REPLACE INTO cache VALUES(?,?)", (cache_key(m, "after", c), dump(b)))
    outcome = classify(c, a, b, set(condition_edits(db, m, job, c, a, b)))
    db.execute("INSERT INTO result VALUES(?,?,?,?)", (job, c["id"], dump(outcome), int(reuse)))
    enqueue(db, m, job, outcome)
    db.execute("UPDATE job SET selected=selected+? WHERE id=?", (calls, job))


def drive(db, home, job, budget):
    budget.begin()
    state, m = load_job(db, job)
    if state["state"] == "done":
        return summary(db, job)
    try:
        if state["state"] == "import":
            for side in ("before", "after"):
                for s in m[side].values():
                    ingest(db, home, s, budget, job)
            with db:
                db.execute("UPDATE job SET state='diff' WHERE id=?", (job,))
        if state["state"] != "assess":
            for sid in m["before"]:
                detect(db, m, job, sid, budget)
            with db:
                db.execute("UPDATE job SET state='assess' WHERE id=?", (job,))
        count = 0
        for c in m["claims"]:
            if db.execute("SELECT 1 FROM result WHERE job=? AND claim=?", (job, c["id"])).fetchone():
                continue
            budget.guard()
            evaluate_one(db, m, c, job, state["full"])
            count += 1
            if count % min(budget.batch, 32) == 0:
                budget.commit(db, job)
        db.execute("UPDATE job SET state='done' WHERE id=?", (job,))
        budget.commit(db, job)
        return summary(db, job)
    except Paused as e:
        db.commit()
        return {**summary(db, job), "paused": str(e)}


def run(plan, work, *, root=None, full=False, **limits):
    """Ingest an explicit before/after pair. Accept a plan dict or a JSON path."""
    if not isinstance(plan, dict):
        path = Path(plan)
        root = path.resolve().parent
        plan = parse(path.read_bytes())
    from .contract import validate

    validate(plan)
    with writer(work), journal(work, plan["project"]) as db:
        budget = Budget(work, **limits)
        job = stage(db, work, plan, Path(root) if root is not None else Path.cwd(), budget, full)
        return drive(db, work, job, budget)


def resume(work, job, **limits):
    """Continue against captured bytes. Original input files are not required."""
    with writer(work), journal(work) as db:
        _, m = load_job(db, job)
        for sha in object_ids(m):
            require(filehash(object_path(work, sha)) == sha, "corrupt object")
        budget = Budget(work, **limits)
        try:
            validate_cached_csv(db, work, m, budget)
        except Exception:
            with db:
                db.execute("UPDATE head SET blocked=1 WHERE job=?", (job,))
            raise
        return drive(db, work, job, budget)


def status(work, job):
    with journal(work) as db:
        return summary(db, job)


def jobs(work):
    with journal(work) as db:
        for row in db.execute("SELECT id,state,created,batches,full FROM job ORDER BY created DESC"):
            yield dict(row)


def results(work, job, *, only=None, changes=False):
    with journal(work) as db:
        done_job(db, job)
        yield from result_rows(db, job, only=only, changes=changes)


def impact(work, job):
    """Stream the affected output-to-claim edges, sorted by output."""
    with journal(work) as db:
        done_job(db, job)
        sql = """SELECT d.value,r.claim,json_extract(r.body,'$.state') state
             FROM result r JOIN json_each(r.body,'$.rule.outputs') d
             WHERE r.job=? AND json_extract(r.body,'$.requires_review')=1
             ORDER BY d.value,r.claim"""
        for output, cid, state in db.execute(sql, (job,)):
            yield dict(output=output, claim=cid, state=state)


def deltas(work, job):
    """A private activity stream. Keep unavailable sources out of row removals."""
    with journal(work) as db:
        m = done_job(db, job)
        for sid in m["before"]:
            a, b = m["before"][sid], m["after"][sid]
            changed = sorted(
                k for k in a.keys() | b.keys() if k not in ("ds", "size") and a.get(k) != b.get(k)
            )
            yield dict(
                kind="edition",
                source=sid,
                fields=changed,
                before={k: a.get(k) for k in changed},
                after={k: b.get(k) for k in changed},
            )
            for key, kind in db.execute(
                "SELECT k,kind FROM delta WHERE job=? AND source=? ORDER BY k", (job, sid)
            ):
                yield dict(kind=kind, source=sid, key=key)


def object_ids(m):
    return {s["sha256"] for side in ("before", "after") for s in m[side].values() if "ds" in s}


def trace(work, job, claim, *, changes=False):
    """Private, streaming trace. Includes historical rows even for withdrawn sources."""
    with journal(work) as db:
        m = done_job(db, job)
        row = find_result(db, job, claim)
        yield {"kind": "assessment", "assessment": row}
        for side in ("before", "after"):
            for role, sel in selectors(rule_for(row["rule"], side)):
                sid = sel["source"]
                s = m[side][sid]
                yield {"kind": "metadata", "side": side, "role": role, "source": sid, "spec": s}
                if changes:
                    continue
                for rec, data, hit in matches(db, m, side, sel):
                    origin = s if rec.ds == s.get("ds") else m["before"][sid]
                    yield {
                        "kind": "record",
                        "side": side,
                        "role": role,
                        "source": sid,
                        "key": rec.key,
                        "row": data,
                        "matched": hit,
                        "ambiguous": rec.duplicate,
                        "location": rec.address,
                        "version": s["version"],
                        "object_version": origin["version"],
                        "raw_sha256": origin["sha256"],
                        "normalized_sha256": digest(data),
                    }
        if changes:
            yield from explain_change(db, m, job, row["rule"])


def review(work, job, claim, decision, note):
    require(
        decision in ("confirmed", "needs_edit", "defer") and isinstance(note, str) and note.strip(),
        "provide a decision and a note",
    )
    with journal(work) as db, db:
        done_job(db, job)
        find_result(db, job, claim)
        seq = db.execute(
            "INSERT INTO review(job,claim,decision,note,recorded) VALUES(?,?,?,?,?)",
            (job, claim, decision, note, time.time()),
        ).lastrowid
        return {"job": job, "claim": claim, "record": seq, "decision": decision}


def reviews(work, job):
    with journal(work) as db:
        done_job(db, job)
        for row in db.execute("SELECT * FROM review WHERE job=? ORDER BY seq", (job,)):
            yield dict(row)


def verify(work, job, *, rebuild=False, unit_bytes=None, reserve=None, batch=4096):
    """Recheck raw digests and optionally compare materialized evidence with a fresh import."""
    require(
        rebuild or (unit_bytes is None and reserve is None and batch == 4096),
        "resource overrides require a rebuild",
    )
    with journal(work) as db:
        m = done_job(db, job)
        require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "damaged database")
        objects = object_ids(m)
        for sha in objects:
            require(filehash(object_path(work, sha)) == sha, "corrupt or missing object")
        check = {"job": job, "objects": len(objects), "rebuild": rebuild, "claims_compared": 0}
        if rebuild:
            plan = parse(dump(m))
            for side in ("before", "after"):
                for s in plan[side].values():
                    if s.pop("ds", None):
                        s.pop("size")
                        s["path"] = s["sha256"]
            with tempfile.TemporaryDirectory(dir=Path(work)) as tmp:
                report = run(
                    plan,
                    tmp,
                    root=Path(work) / "objects",
                    full=True,
                    unit_bytes=unit_bytes,
                    reserve=reserve,
                    batch=batch,
                )
                if report["phase"] != "done":
                    raise Paused("rebuild paused. Adjust resources and restart verification")
                import itertools

                from .integrity import compare_materialized

                with journal(tmp) as fresh:
                    compare_materialized(db, fresh, m, job, report["job"])

                original = result_rows(db, job)
                replay = results(tmp, report["job"])
                for a, b in itertools.zip_longest(original, replay):
                    require(a == b, "recomputed outcome mismatch")
                    check["claims_compared"] += 1
                require(check["claims_compared"] == len(plan["claims"]), "missing results")
        return check


def backup(work, target):
    """Portable snapshot. Use its directory as --work to restore."""
    target = Path(target).absolute()
    require(
        not target.exists() and not target.resolve().is_relative_to(Path(work).resolve()),
        "backup needs a new directory outside the workspace",
    )
    with writer(work), journal(work) as db:
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            p = Path(tmp) / "copy"
            p.mkdir(mode=0o700)
            (p / "objects").mkdir(mode=0o700)
            out = sqlite3.connect(p / "journal.db")
            try:
                db.backup(out)
                require(out.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "invalid backup")
                refs = set()
                for (job,) in out.execute("SELECT id FROM job"):
                    refs.update(object_ids(load_job(db, job)[1]))
                for sha in refs:
                    dst = object_path(p, sha)
                    shutil.copyfile(object_path(work, sha), dst)
                    require(filehash(dst) == sha, "corrupt backup object")
            finally:
                out.close()
            os.rename(p, target)
            return {"objects": len(refs), "verified": True}
