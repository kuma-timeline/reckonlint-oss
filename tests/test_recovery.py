"""On-disk restart, concurrency, corruption and capture regressions."""

import hashlib
import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import reckonlint as rl
from reckonlint.contract import dump
from reckonlint.storage import writer

from .cases import RESULT, SAME, pair, rows


def as_file(spec, file, fmt):
    spec.pop("rows")
    spec.update(path=file, format=fmt)
    return spec


class Durability(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.work = self.base / "working"

    def test_resume_after_each_commit_and_lost_input(self):
        old = b'\xef\xbb\xbfcode,label,units\r\nX,"first\r\nsecond",15\r\nY,OK,5\r\n'
        new = old.replace(b",15", b",25") + b"Z,final,8\r\n"
        p = pair([], [])
        for sid, raw in [("before", old), ("after", new)]:
            (self.base / sid).write_bytes(raw)
            s = as_file(p[sid]["s"], sid, "csv")
            s.update(columns={"code": "id", "units": "value"})
        p["claims"] = [dict(p["claims"][0], id=f"k{i}") for i in range(6)]
        rep = rl.run(p, self.work, root=self.base, batch=1, batches=0)
        self.assertEqual(rep["phase"], "import")
        job = rep["job"]
        (self.base / "before").unlink()
        (self.base / "after").unlink()
        states = set()
        last = -1
        while rep["phase"] != "done":
            states.add(rep["phase"])
            self.assertGreater(rep["batches"], last)
            last = rep["batches"]
            rep = rl.resume(self.work, job, batch=1, batches=1)
        self.assertEqual(states, {"import", "diff", "assess"})
        self.assertEqual((rep["checked"], rep["changed_keys"], rep["evaluations"]), (6, 2, 7))
        self.assertEqual(rep["states"], {RESULT: 6})
        self.assertEqual(rl.resume(self.work, job), rep)
        records = [x for x in rl.trace(self.work, job, "k1") if x["kind"] == "record"]
        self.assertEqual(
            [x["location"] for x in records],
            [
                "csv:end-line:3",
                "csv:end-line:4",
                "csv:end-line:3",
                "csv:end-line:4",
                "csv:end-line:5",
            ],
        )
        self.assertEqual(records[0]["row"]["label"], "first\r\nsecond")
        self.assertEqual(rl.verify(self.work, job, rebuild=True)["claims_compared"], 6)

    def test_rollback_uncommitted_assessment(self):
        from reckonlint import project

        p = pair(rows(("A", 1)), rows(("A", 2)))
        p["claims"] = [dict(p["claims"][0], id=f"k{i}") for i in range(37)]
        original = project.evaluate_one

        def crash(db, m, c, job, full):
            original(db, m, c, job, full)
            if c["id"] == "k33":
                raise KeyboardInterrupt()

        with patch.object(project, "evaluate_one", crash), self.assertRaises(KeyboardInterrupt):
            rl.run(p, self.work)
        job = next(rl.jobs(self.work))["id"]
        self.assertEqual(rl.status(self.work, job)["checked"], 32)
        with self.assertRaises(rl.Problem):
            rl.packet(self.work, job)
        rep = rl.resume(self.work, job)
        self.assertEqual((rep["checked"], rep["pending"], rep["changed_keys"]), (37, 37, 1))
        self.assertEqual(rl.verify(self.work, job, rebuild=True)["claims_compared"], 37)

    def test_staged_backup_and_pinned_object(self):
        p = pair(rows(("X", 2)), rows(("X", 3)))
        first = rl.run(p, self.work, batches=0)
        copy_path = self.base / "other"
        self.assertEqual(rl.backup(self.work, copy_path), {"objects": 2, "verified": True})
        rep = rl.resume(copy_path, first["job"])
        self.assertEqual(rep["states"], {RESULT: 1})
        for side in ("before", "after"):
            s = p[side]["s"]
            s.pop("rows")
            s.update(pinned=True, sha256=rep["inputs"][side + "/s"]["sha256"])
        self.assertEqual(rl.run(p, copy_path), rep)
        self.assertEqual(rl.status(self.work, first["job"])["phase"], "import")
        self.assertEqual(rl.verify(copy_path, rep["job"], rebuild=True)["claims_compared"], 1)
        for dest in (copy_path, self.work / "backup"):
            with self.assertRaises(rl.Problem):
                rl.backup(self.work, dest)

    def test_detect_corrupt_object_and_journal(self):
        rep = rl.run(pair([], [], "absent"), self.work)
        job = rep["job"]
        with closing(sqlite3.connect(self.work / "journal.db")) as db, db:
            db.execute("UPDATE result SET body='{}'")
        with self.assertRaises(rl.Problem):
            rl.verify(self.work, job, rebuild=True)
        key = rep["inputs"]["before/s"]["sha256"]
        (self.work / "objects" / key).write_bytes(b"corrupt")
        with self.assertRaises(rl.Problem):
            rl.verify(self.work, job)
        with self.assertRaises(rl.Problem):
            rl.resume(self.work, job)
        with self.assertRaises(rl.Problem):
            rl.backup(self.work, self.base / "bad-backup")
        self.assertFalse((self.base / "bad-backup").exists())

    def test_rebuild_checks_witnesses_outside_selected_group(self):
        p = pair(
            [dict(id="a", value="2", year="25"), dict(id="b", value="4", year="24")],
            [dict(id="a", value="3", year="25"), dict(id="b", value="4", year="24")],
            before={"index": ["year"]},
            after={"index": ["year"]},
            rule={"select": {"source": "s", "where": {"year": "25"}}},
        )
        job = rl.run(p, self.work)["job"]
        with self.assertRaises(rl.Paused):
            rl.verify(self.work, job, rebuild=True, unit_bytes=8)
        with self.assertRaises(rl.Problem):
            rl.verify(self.work, job, unit_bytes=512)
        self.assertEqual(
            rl.verify(self.work, job, rebuild=True, batch=1, unit_bytes=512)["claims_compared"], 1
        )
        for i, sql in enumerate(
            (
                "UPDATE fact SET address='misplaced' WHERE k='b'",
                "UPDATE fact SET body='{}' WHERE k='b'",
                "DELETE FROM tag WHERE k='b'",
                "DELETE FROM delta_tag",
                "DELETE FROM delta",
                "UPDATE dataset SET n=n+1",
            )
        ):
            with self.subTest(sql=sql):
                copy = self.base / ("damaged-" + str(i))
                rl.backup(self.work, copy)
                with closing(sqlite3.connect(copy / "journal.db")) as db, db:
                    self.assertGreater(db.execute(sql).rowcount, 0)
                # Input digests and the displayed total still match.
                self.assertEqual(rl.verify(copy, job)["objects"], 2)
                with self.assertRaisesRegex(rl.Problem, "stored evidence"):
                    rl.verify(copy, job, rebuild=True)

    def test_journal_missing_a_result_cannot_pass_a_clean_check(self):
        p = pair(rows(("A", 1)), rows(("A", 1)))
        job = rl.run(p, self.work)["job"]
        with closing(sqlite3.connect(self.work / "journal.db")) as db, db:
            db.execute("DELETE FROM result WHERE job=?", (job,))
        with self.assertRaisesRegex(rl.Problem, "incomplete assessment journal"):
            rl.run(p, self.work)

    def test_small_progress_row_and_manifest_checks(self):
        p = pair(rows(("A", 3)), rows(("A", 4)))
        p["claims"] = [dict(p["claims"][0], id=f"i{k}", title="x" * 2000) for k in range(44)]
        j = rl.run(p, self.work)["job"]
        with closing(sqlite3.connect(self.work / "journal.db")) as db, db:
            self.assertNotIn("manifest", {row[1] for row in db.execute("PRAGMA table_info(job)")})
            self.assertGreater(db.execute("SELECT length(body) FROM rules").fetchone()[0], 88000)
            db.execute("UPDATE rules SET body='[]'")
        with self.assertRaises(rl.Problem):
            rl.verify(self.work, j)
        with self.assertRaises(rl.Problem):
            rl.resume(self.work, j)
        with closing(sqlite3.connect(self.work / "journal.db")) as db, db:
            db.execute("UPDATE edition SET n=1")
        with self.assertRaises(rl.Problem):
            rl.status(self.work, j)
        with self.assertRaises(rl.Problem):
            rl.packet(self.work, j)

    def test_distinct_local_keys_same_provenance(self):
        p = pair(rows(("X", 1)), rows(("X", 2)))
        first = rl.run(p, self.work)
        fresh = self.base / "independent"
        unrelated = pair(rows(("Y", 11)), rows(("Y", 15)))
        for side in ("before", "after"):
            unrelated[side]["s"]["version"] += "-unrelated"
        rl.run(unrelated, fresh)
        second = rl.run(p, fresh)
        self.assertEqual(first["job"], second["job"])
        keys = []
        for work in [self.work, fresh]:
            with closing(sqlite3.connect(work / "journal.db")) as db, db:
                keys.append(db.execute("SELECT ds FROM fact WHERE k='X' ORDER BY ds").fetchall())
        self.assertNotEqual(*keys)
        self.assertEqual(
            list(rl.trace(self.work, first["job"], "sample")),
            list(rl.trace(fresh, second["job"], "sample")),
        )
        self.assertEqual(rl.verify(fresh, second["job"], rebuild=True)["claims_compared"], 1)

    def test_local_only_and_isolation(self):
        p = pair([], [], "absent")
        with writer(self.work):
            with self.assertRaises(rl.Problem):
                rl.run(p, self.work)
        a = rl.run(p, self.work)
        with self.assertRaises(rl.Problem):
            rl.run(dict(p, project="other"), self.work)
        self.assertEqual(rl.status(self.work, a["job"])["states"], {SAME: 1})
        with self.assertRaises(rl.Problem):
            rl.run(pair([], rows(("Q", 3)), "absent"), self.work)
        self.assertFalse(rl.status(self.work, a["job"])["current"])
        if os.name == "posix":
            other = self.base / "shared"
            other.mkdir()
            other.chmod(0o755)
            with self.assertRaises(rl.Problem):
                rl.run(p, other)

    def test_free_space_before_and_after_stage(self):
        plan = pair(rows(("A", 50)), rows(("A", 53)))
        with self.assertRaises(rl.Paused):
            rl.run(plan, self.work, reserve=2**62)
        self.assertFalse(list(rl.jobs(self.work)))
        self.assertFalse(list((self.work / "objects").glob(".stage-*")))
        rep = rl.run(plan, self.work, batches=0)
        held = rl.resume(self.work, rep["job"], reserve=2**62)
        self.assertIn("space", held["paused"])
        self.assertEqual(rl.resume(self.work, rep["job"])["states"], {RESULT: 1})

    def test_patch_ownership_and_trace(self):
        a = rows(("old", 12), ("stay", 2), ("change", 3))
        sha = hashlib.sha256(b"".join((dump(r) + "\n").encode() for r in a)).hexdigest()
        ops = [dict(id="old", _delete=True), dict(id="change", value="4"), dict(id="new", value="7")]
        p = pair(a, ops, after={"format": "patch", "base_sha256": sha})
        rep = rl.run(p, self.work)
        records = [
            r
            for r in rl.trace(self.work, rep["job"], "sample")
            if r.get("side") == "after" and r["kind"] == "record"
        ]
        self.assertEqual(
            {r["key"]: r["object_version"] for r in records}, {"stay": "1", "change": "2", "new": "2"}
        )
        self.assertEqual([r["raw_sha256"] for r in records if r["key"] == "stay"], [sha])
        for i, bad in enumerate(
            (
                [dict(id="missing", _delete=True)],
                ops + [ops[1]],
                [dict(id="old", _delete=True, value="0")],
            )
        ):
            p["after"]["s"]["rows"] = bad
            with self.assertRaises(rl.Problem):
                rl.run(p, self.base / f"bad{i}", batch=1)
        p["after"]["s"]["base_sha256"] = "0" * 64
        with self.assertRaises(rl.Problem):
            rl.run(p, self.base / "wrong-base")
