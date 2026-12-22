"""Validate check output using the command-line entry point and isolated local summaries."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from reckonlint import Problem, init_brief
from reckonlint.feedback import (
    MAX_ANNOTATIONS,
    SUMMARY_BYTES,
    _escape,
    _property,
    _value,
    empty,
    render,
    safe_target,
)
from reckonlint.pull import BRIEF, POLICY, inspect_pair
from reckonlint.trial import DEMO_POLICY
from scripts.prepare_ci import NAME, stage

ROOT = Path(__file__).resolve().parents[1]
DOC = "brief.md"
HIDDEN = "local_ONLY_231"


def write(path, s):
    path.write_text(s, encoding="utf-8", newline="\n")


class Output(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.base, self.head = self.home / "base", self.home / "head"
        init_brief(self.base)
        shutil.copytree(self.base, self.head)
        self.summary = self.home / "step.md"

    def cli(self, *flags):
        env = os.environ.copy()
        env["GITHUB_STEP_SUMMARY"] = str(self.summary)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run(
            [sys.executable, "-B", "-m", "reckonlint", "pr", str(self.base), str(self.head), *flags],
            cwd=ROOT,
            capture_output=True,
            encoding="utf-8",
            timeout=45,
            env=env,
        )

    def allow(self):
        for f in (self.base, self.head):
            shutil.copyfile(DEMO_POLICY, f / POLICY)

    def test_redacted_cli_default_private_and_public(self):
        self.allow()
        p = self.head / DOC
        note = (
            "\n::"
            + "warning::"
            + HIDDEN
            + "\n"
            + "<img alt="
            + HIDDEN
            + ">\n"
            + "|"
            + HIDDEN
            + "|x|\n"
        )
        write(p, note + p.read_text(encoding="utf-8").replace("+0.1%", "918273.6%", 1))
        self.summary.touch()
        proc = self.cli("--github")
        summary = self.summary.read_text(encoding="utf-8")
        self.assertEqual((proc.returncode, proc.stderr), (1, ""))
        self.assertEqual(json.loads(proc.stdout)["review"], 1)
        self.assertIn("ReckonLint · Review", summary)
        for text in (
            "::",
            HIDDEN,
            "918273",
            "0.0%",
            "brief.md",
            "aug",
            "uk-gdp",
            "2026-07",
            "October",
        ):
            self.assertNotIn(text, summary + proc.stdout + proc.stderr)
        self.summary.unlink()
        self.summary.touch()
        proc = self.cli("--github", "--public")
        summary = self.summary.read_text(encoding="utf-8")
        self.assertEqual((proc.returncode, proc.stderr), (1, ""))
        result, cmd = proc.stdout.splitlines()
        self.assertEqual(json.loads(result)["omitted"], 0)
        self.assertEqual(
            cmd,
            "::error file=brief.md,line=7,title=ReckonLint::Check the marked number against the selected edition. Expected 0.0%25.",
        )
        self.assertIn("brief.md#L7", summary)
        self.assertIn("Expected 0.0%.", summary)
        for text in (HIDDEN, "918273", "<img", "monthly GDP", "2026-07", "October", "::warning"):
            self.assertNotIn(text, summary + proc.stdout + proc.stderr)
        self.assertEqual(self.cli("--counts", "--public").returncode, 3)
        self.assertEqual(self.cli("--counts", "--github").returncode, 3)
        self.assertEqual(self.summary.read_text(encoding="utf-8"), summary)

    def test_summary_requires_fresh_regular_step_file(self):
        self.allow()
        for file in (self.summary, self.head / DOC, self.base / "2026-10.csv", self.base / "empty"):
            self.summary = file
            if self.summary.name == "empty":
                self.summary.touch()
            old = self.summary.read_bytes() if self.summary.exists() else None
            p = self.cli("--github", "--public")
            self.assertEqual((p.returncode, p.stdout), (3, ""))
            self.assertEqual(self.summary.read_bytes() if self.summary.exists() else None, old)
        victim = self.home / "blank"
        victim.touch()
        self.summary = self.home / "linked"
        self.summary.symlink_to(victim)
        self.assertEqual(self.cli("--github").returncode, 3)
        self.summary.unlink()
        os.link(victim, self.summary)
        self.assertEqual(self.cli("--github").returncode, 3)
        self.assertEqual(victim.read_bytes(), b"")

    def test_changed_public_policy_cannot_enable_output(self):
        self.summary.touch()
        write(self.head / POLICY, "bad " + HIDDEN)
        p = self.cli("--github", "--public")
        self.assertEqual(p.returncode, 2)
        self.assertEqual(json.loads(p.stdout)["reason"], "policy")
        self.assertNotIn(HIDDEN, self.summary.read_text(encoding="utf-8") + p.stdout + p.stderr)
        self.assertIn("ReckonLint · Hold", self.summary.read_text(encoding="utf-8"))

    def test_unicode_path_location_and_allowlist(self):
        target = "記事/報告-1.md"
        for f in (self.base, self.head):
            (f / "記事").mkdir()
            (f / DOC).rename(f / target)
            write(f / BRIEF, (f / BRIEF).read_text(encoding="utf-8").replace(DOC, target))
            write(
                f / POLICY,
                'schema="reckonlint-pr/1"\n[publish]\naug={file="' + target + '",show="location"}',
            )
        self.summary.touch()
        p = self.cli("--github", "--public")
        self.assertEqual(p.returncode, 1)
        self.assertIn("::error file=" + target + ",line=3,", p.stdout)
        self.assertNotIn("Expected", p.stdout)
        self.assertNotIn("0.0%", self.summary.read_text(encoding="utf-8"))
        for f in (self.base, self.head):
            write(
                f / POLICY, 'schema="reckonlint-pr/1"\n[publish]\naug={file="wrong.md",show="value"}'
            )
        self.assertEqual(inspect_pair(self.base, self.head, public=True)["exit"], 3)

    def test_annotation_budget_is_not_a_check_budget(self):
        count = 125
        data = "".join(f'x{i} = {{ row="2026-08",edition="latest" }}\n' for i in range(count))
        body = "".join(f"Test <!--rl:x{i}-->+0.1%<!--/rl-->.\n" for i in range(count))
        rules = 'schema="reckonlint-pr/1"\n[publish]\n' + "".join(
            f'x{i}={{file="brief.md",show="value"}}\n' for i in range(count)
        )
        for d in (self.base, self.head):
            q = (d / BRIEF).read_text(encoding="utf-8")
            write(
                d / BRIEF,
                q[: q.index("[claims]")] + "[claims]\n" + data + "\n" + q[q.index("[editions.") :],
            )
            write(d / DOC, body)
            write(d / POLICY, rules)
        r = inspect_pair(self.base, self.head, public=True)
        summary, commands = render(r)
        self.assertEqual(
            (r["exit"], r["review"], r["checked"], r["omitted"]),
            (1, count, count, count - MAX_ANNOTATIONS),
        )
        self.assertEqual(len(commands), 10)
        self.assertLess(len(summary.encode()), SUMMARY_BYTES)
        self.assertIn(str(count - MAX_ANNOTATIONS) + " review", summary)
        self.assertEqual(len(set(commands)), 10)
        compact = inspect_pair(self.base, self.head)
        self.assertEqual((compact["review"], compact["omitted"]), (count, count))
        self.assertNotIn("brief.md", str(compact))

    def test_controls_never_reach_markdown_or_runner(self):
        self.assertEqual(_escape("%\r\n"), "%25%0D%0A")
        self.assertEqual(_property("x:,\r\n%"), "x%3A%2C%0D%0A%25")
        r = empty(1, "review")
        item = dict(file="news.md", line=7, kind="number", value="12.0%")
        r.update(review=1, checked=1, annotations=[item])
        for key, bad in (
            (
                "file",
                [
                    "a\nb.md",
                    "a\x1bb.md",
                    "a:b.md",
                    "a,b.md",
                    "a%0A.md",
                    "../a.md",
                    "./a.md",
                    "a//b.md",
                    "a\\b.md",
                    "<b>.md",
                    "[x](y).md",
                    "\x60x.md",
                    "a\u202eb.md",
                    "a.html",
                    "a" * 180 + ".md",
                    "/a.md",
                    ".Git/a.md",
                    "e\u0301.md",
                ],
            ),
            ("line", [0, -1, 2**32, True, "1:"]),
            ("value", ["1.0%\n", "1.0\r", "::", "<i>", "4" * 41, "１", "2e9", "NaN"]),
        ):
            for x in bad:
                with self.subTest(key=key, x=x):
                    r["annotations"] = [dict(item, **{key: x})]
                    with self.assertRaises(Problem):
                        render(r)
                    if key == "file":
                        self.assertFalse(safe_target(x))
        self.assertIsNone(_value("1" * 345))
        self.assertEqual(_value("+1.1000%"), "1.1%")

    def test_sample_stage_without_installation(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as z:
            for src in DEMO_POLICY.parent.iterdir():
                if src.is_file():
                    z.writestr("reckonlint/starter/" + src.name, src.read_bytes())
        wheel = self.home / NAME
        wheel.write_bytes(stream.getvalue())
        expected = hashlib.sha256(wheel.read_bytes()).hexdigest()
        for flag in (True, False):
            dest = self.home / str(flag)
            stage(wheel, expected, dest, example=True, public=flag)
            self.assertEqual((dest / POLICY).exists(), flag)
            action = (dest / ".github/workflows/reckonlint.yml").read_text(encoding="utf-8")
            self.assertEqual("--github --public" in action, flag)
            self.assertEqual("--github --counts" in action, not flag)
            self.assertEqual((dest / BRIEF).read_bytes(), (self.base / BRIEF).read_bytes())
            self.assertEqual((dest / DOC).read_bytes(), (self.base / DOC).read_bytes())
