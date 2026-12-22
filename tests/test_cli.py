"""Black-box offline exercise of the documented module entry point."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from .cases import pair, rows

ROOT = Path(__file__).resolve().parents[1]


class CLIIntegration(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)

    def cli(self, *args, exit=0):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "reckonlint", *map(str, args)],
            capture_output=True,
            cwd=self.home,
            env=dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1"),
            check=False,
        )
        self.assertEqual(result.returncode, exit, result.stderr.decode())
        return [json.loads(b) for b in result.stdout.splitlines()]

    def test_editor_schema(self):
        from reckonlint.contract import META, OPS, SCHEMA

        schema = self.cli("schema")[0]
        self.assertEqual(schema["properties"]["schema"]["const"], SCHEMA)
        self.assertEqual(set(schema["$defs"]["claim"]["properties"]["op"]["enum"]), OPS)
        self.assertEqual(set(schema["$defs"]["scope"]["properties"]), set(META))
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema, json.loads((ROOT / "reckonlint/plan.schema.json").read_bytes()))

    def test_readme_and_machine_workflow(self):
        d = self.home
        (a,) = self.cli(
            "demo", "--html", "ja.html", "--lang", "ja", "--copy-plan", "plan.json", "--work", "demo"
        )
        self.assertEqual(a["review"], 3)
        self.assertIn("見直し", (d / "ja.html").read_text(encoding="utf-8"))
        self.assertTrue(self.cli("validate", "plan.json")[0]["structure_valid"])
        (rep,) = self.cli("check", "plan.json", "--batches", "0", exit=2)
        job = rep["job"]
        self.assertEqual(rep["phase"], "import")
        self.assertEqual(self.cli("jobs")[0]["id"], job)
        (current,) = self.cli("resume", job, "--packet-budget", "12000", exit=1)
        self.assertEqual((current["overview"]["review"], current["remaining"]), (3, 0))
        (packet,) = self.cli("packet", job)
        self.assertEqual(current["items"], packet["items"])
        self.assertEqual(self.cli("ack", job, packet["receipt"])[0]["acknowledged"], 3)
        self.assertEqual(self.cli("status", job)[0]["pending"], 0)
        self.assertEqual(len(self.cli("report", job, "--changes")), 3)
        self.assertEqual(len(self.cli("report", job, "--claim", "leader")), 1)
        self.assertEqual(len(self.cli("impact", job)), 4)
        self.assertEqual(sum(x["kind"] == "added" for x in self.cli("diff", job)), 1)
        changes = self.cli("trace", job, "leader", "--changes")
        self.assertEqual(changes[-1]["key"], "D")
        self.cli("review", job, "leader", "defer", "--note", "Await confirmation")
        self.assertEqual(self.cli("reviews", job)[0]["decision"], "defer")
        self.assertTrue(self.cli("backup", "recovered")[0]["verified"])
        self.assertEqual(
            self.cli("verify", job, "--rebuild", "--work", "recovered")[0]["claims_compared"], 5
        )
        self.assertFalse(self.cli("report", job, "--claim", "missing", exit=3))
        self.assertFalse(self.cli("verify", job, "--rebuild", "--unit-bytes", 10, exit=2))
        self.assertEqual(
            self.cli(
                "verify", job, "--rebuild", "--unit-bytes", 20000, "--reserve", 16384, "--batch", 1
            )[0]["claims_compared"],
            5,
        )

    def test_historical_clean_job_cannot_pass_a_current_gate(self):
        self.assertTrue(self.cli("doctor")[0]["sqlite_json"])
        (self.home / "queue").mkdir(mode=0o700)
        clean = pair([], [], "absent", project="one")
        file = self.home / "old"
        file.write_text(json.dumps(clean))
        (first,) = self.cli("check", file, "--work", "queue/p-one")
        self.assertTrue(first["current"])
        clean["after"]["s"].update(version="new", rows=rows(("A", 1)))
        (self.home / "new").write_text(json.dumps(clean))
        self.cli("check", "new", "--work", "queue/p-one", exit=1)
        for cmd, name in [("resume", first["job"]), ("check", "old")]:
            (old,) = self.cli(cmd, name, "--work", "queue/p-one", exit=2)
            self.assertFalse(old["current"])
            self.assertEqual(old["review"], 0)
            (stale,) = self.cli(
                cmd, name, "--work", "queue/p-one", "--packet-budget", "12000", exit=2
            )
            self.assertEqual(stale, {"job": first["job"], "phase": "done", "current": False})
        (self.home / "jobs").write_text('{"project":"one","plan":"old"}\n')
        self.assertEqual(self.cli("batch", "jobs", "--work", "queue", exit=2)[0]["exit"], 2)

    def test_exit_codes_and_no_secret_in_diagnostic(self):
        plan = pair([], [], "absent")
        (self.home / "plan").write_text(json.dumps(plan))
        self.cli("check", "plan")
        plan["after"]["s"].update(version="3", completeness="unknown")
        (self.home / "plan").write_text(json.dumps(plan))
        self.cli("check", "plan", exit=2)
        self.cli("check", exit=3)
        (self.home / "plan").write_text('{"secret-private-marker":"a"}')
        result = subprocess.run(
            [sys.executable, "-B", "-m", "reckonlint", "check", "plan"],
            capture_output=True,
            cwd=self.home,
            env=dict(os.environ, PYTHONPATH=str(ROOT)),
            check=False,
        )
        self.assertEqual(result.returncode, 3)
        self.assertNotIn(b"secret-private-marker", result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_queue_error_is_local(self):
        d = self.home
        queue = d / "queue.jsonl"
        queue.write_text("")
        self.assertEqual(self.cli("batch", queue, "--work", "empty", exit=3), [])
        for name in ["first", "second"]:
            (d / name).write_text(json.dumps(pair(rows(("a", 1)), rows(("a", 1)), project=name)))
        queue.write_text(
            '{"project":"first","plan":"first"}\nnot-json\n{"project":"second","plan":"second"}\n'
        )
        replies = self.cli("batch", queue, "--work", "work", exit=3)
        self.assertEqual([x["exit"] for x in replies], [0, 3, 0])
        self.assertTrue(
            all((d / "work" / ("p-" + name) / "journal.db").is_file() for name in ("first", "second"))
        )
        queue.write_text(json.dumps(dict(project="first", resume=replies[0]["result"]["job"])) + "\n")
        self.assertEqual(self.cli("batch", queue, "--work", "work")[0]["exit"], 0)
