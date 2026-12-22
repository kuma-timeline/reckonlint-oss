"""Regression checks for review decisions across checkout boundaries."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from reckonlint import Problem, brief, draft, init_brief
from reckonlint.pull import BRIEF, FLOW, NEXT, PLAN, POLICY, WHEEL, advance, inspect_pair
from reckonlint.trial import DEMO_POLICY, trial

HERE = Path(__file__).resolve().parents[1]
DOC = "brief.md"
AUG = "<!--rl:aug-->+0.1%<!--/rl-->"
FIX = AUG.replace("+0.1", "0.0")


def change(path, old, new):
    body = path.read_text(encoding="utf-8")
    assert body.count(old) == 1, old
    path.write_text(body.replace(old, new), encoding="utf-8", newline="\n")


def save(path, text):
    path.write_text(text, encoding="utf-8", newline="\n")


def copy_plan(folder):
    src = HERE / "examples/cldr"
    shutil.copyfile(src / "population.json", folder / PLAN)
    for f in ("population-45.csv", "population-47.csv"):
        shutil.copyfile(src / f, folder / f)


class Pair(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.a, self.b = self.home / "base", self.home / "head"
        init_brief(self.a)
        shutil.copytree(self.a, self.b)
        self.doc = self.b / DOC
        self.reg = self.b / BRIEF
        self.original = self.reg.read_text(encoding="utf-8")

    def check(self, status, reason=None, **options):
        r = inspect_pair(self.a, self.b, **options)
        self.assertEqual(r["exit"], status, r)
        if reason:
            self.assertEqual(r["reason"], reason)
        if status in (2, 3):
            self.assertFalse(r["annotations"])
        return r

    def allow(self):
        for d in (self.a, self.b):
            shutil.copyfile(DEMO_POLICY, d / POLICY)

    def test_default_is_quiet_only_fixed_article_passes(self):
        r = self.check(1, "review")
        self.assertEqual((r["checked"], r["review"], r["omitted"]), (3, 1, 1))
        self.assertEqual(r, self.check(1, public=True))
        for secret in (DOC, "aug", "0.1%", "0.0%", "2026", "monthly"):
            self.assertNotIn(secret, json.dumps(r))
        change(self.doc, AUG, FIX)
        r = self.check(0, "clean")
        self.assertEqual(r["matched_update"], 1)
        save(self.b / "unrelated.csv", "id,value\nx,1")
        change(self.doc, "UK real GDP", "UK real GDP in context")
        self.assertEqual(self.check(0), r)
        change(self.doc, "<!--rl:first-->+0.1%", "<!--rl:first-->0.0%")
        self.allow()
        r = self.check(1, public=True)
        self.assertEqual(r["annotations"], [dict(file=DOC, line=4, kind="quote", value=None)])
        self.assertEqual(self.check(1)["annotations"], [])

    def test_new_summary_does_not_reuse_prior_success(self):
        change(self.doc, AUG, FIX)
        self.check(0)
        self.doc.unlink()
        self.check(3, "missing")
        shutil.copyfile(self.a / DOC, self.doc)
        self.check(1)
        self.reg.unlink()
        self.check(2, "registry")
        (self.a / BRIEF).unlink()
        self.check(2, "empty")

    def test_remove_registration_marker_or_both(self):
        change(self.doc, AUG, "0.0%")
        self.check(3)
        lines = self.reg.read_text(encoding="utf-8").splitlines()
        save(self.reg, "\n".join(s for s in lines if not s.startswith("aug ")))
        self.check(2, "registry")
        shutil.copyfile(self.a / DOC, self.doc)
        self.check(2, "registry")
        shutil.copyfile(self.a / BRIEF, self.reg)
        for edit in ("<!--rl:new-->0.0%<!--/rl-->", FIX, "<!--rl:aug-->", "+"):
            shutil.copyfile(self.a / DOC, self.doc)
            change(self.doc, AUG, FIX + edit)
            self.check(3)

    def test_change_rule_or_old_input_cannot_win(self):
        change(self.doc, AUG, FIX)
        change(self.reg, 'edition = "2026-10-15"', 'edition = "latest"')
        self.check(2, "registry")
        shutil.copyfile(self.a / BRIEF, self.reg)
        change(self.reg, 'before = "2026-10-15"', 'before = "2026-11-12"')
        self.check(2, "approval")
        shutil.copyfile(self.a / BRIEF, self.reg)
        change(self.b / "2026-10.csv", "0.1", "0.0")
        self.check(3)
        shutil.copyfile(self.a / "2026-10.csv", self.b / "2026-10.csv")
        change(self.b / "2026-11.csv", "0.0", "0.1")
        change(self.doc, FIX, AUG)
        self.check(3)
        (self.b / "2026-11.csv").unlink()
        self.check(3, "missing")

    def test_control_substitution_and_runtime_errors(self):
        change(self.doc, AUG, FIX)
        for name in (POLICY, FLOW, WHEEL):
            path = self.b / name
            path.parent.mkdir(parents=True, exist_ok=True)
            save(path, "edited")
            self.check(2, "policy", public=True)
            path.unlink()
        for folder in (self.a, self.b):
            (folder / WHEEL).parent.mkdir(parents=True, exist_ok=True)
            save(folder / WHEEL, "old")
        save(self.b / WHEEL, "different")
        self.check(2, "policy")
        save(self.b / WHEEL, "old")
        self.check(0)
        with patch("reckonlint.pull.brief", side_effect=RuntimeError("private diagnostic")):
            r = self.check(3, "runtime")
            self.assertNotIn("private diagnostic", str(r))
        with patch("reckonlint.pull.brief", side_effect=MemoryError):
            self.check(2, "budget")
        with patch("reckonlint.pull.brief", return_value=dict(current=False, phase="done")):
            self.check(2, "incomplete")

    def test_only_complete_reviewed_sources(self):
        for d in (self.a, self.b):
            change(d / BRIEF, 'reuse = "permitted"', 'reuse = "unknown"')
        self.check(2, "permission")
        for d in (self.a, self.b):
            change(d / BRIEF, 'reuse = "unknown"', 'reuse = "local"')
        self.check(1)
        self.allow()
        self.check(2, "permission")
        for d in (self.a, self.b):
            change(d / BRIEF, 'reuse = "local"', 'reuse = "permitted"')
            change(d / BRIEF, 'unit = "percent"', "")
        self.check(2, "coverage")

    def test_missing_pin_unknown_status_withdrawal(self):
        orig = self.reg.read_text(encoding="utf-8")
        for status in ("unavailable", "withdrawn", "superseded", None):
            for d in (self.a, self.b):
                before, rest = orig.split("[editions.2026-11-12]")
                prefix, after = rest.split("revision = ")
                if status:
                    prefix = f'\nstate = "{status}"\nreason = "Stopped"\n'
                else:
                    prefix = prefix.split("sha256 = ")[0]
                save(d / BRIEF, before + "[editions.2026-11-12]" + prefix + "revision = " + after)
            with self.subTest(status=status):
                self.check(2, "availability" if status else "digest", public=True)

    def test_code_link_unicode_and_partial_literals(self):
        for value in (
            "0" + FIX,
            "２" + FIX,
            FIX + "，９",
            FIX + "％",
            "\u200d" + FIX,
            "\\" + FIX,
            "\x60" + FIX + "\x60",
            "<!-- " + FIX + " -->",
            "\x60\x60" + FIX + "\x60\x60",
            "\x60\x60label\n" + FIX + "\x60\x60",
            "\u202e example " + FIX,
            FIX + "+\n",
            FIX + "\u2028",
            "\n    " + FIX,
            "\n~~~md\n" + FIX + "\n~~~\n",
            "\n\x60\x60\x60\n" + FIX + "\n\x60\x60\x60\n",
            FIX + "\rno",
            FIX.replace("0.0", "０.０"),
            FIX.replace("0.0", "1e1"),
            FIX.replace("0.0", "NaN"),
        ):
            with self.subTest(value=value):
                shutil.copyfile(self.a / DOC, self.doc)
                change(self.doc, AUG, value)
                self.check(3)
        shutil.copyfile(self.a / DOC, self.doc)
        change(self.doc, AUG, "増減は" + FIX + "です。")
        self.doc.write_bytes(self.doc.read_bytes().replace(b"\n", b"\r\n"))
        self.check(0)
        self.doc.write_bytes(self.doc.read_bytes() + b"\xff")
        self.check(3)

    def test_no_escape_or_aliases(self):
        self.doc.unlink()
        self.doc.symlink_to(self.a / DOC)
        self.check(3)
        self.doc.unlink()
        os.link(self.a / DOC, self.doc)
        self.check(3)
        self.doc.unlink()
        shutil.copyfile(self.a / DOC, self.doc)
        for path in (
            "../base/brief.md",
            "/brief.md",
            "./brief.md",
            "bad\\\\doc.md",
            "dir/../brief.md",
            ".git/brief.md",
        ):
            for d in (self.a, self.b):
                save(d / BRIEF, self.original.replace('article = "brief.md"', f'article = "{path}"'))
            self.check(3)
        alias = self.home / "alias"
        alias.symlink_to(self.b, target_is_directory=True)
        for x, y in ((self.a, self.a), (self.home, self.b), (self.a, alias)):
            self.assertEqual(inspect_pair(x, y)["exit"], 3)
        for d in (self.a, self.b):
            save(
                d / BRIEF,
                self.original.replace('article = "brief.md"', 'article = "linked/brief.md"'),
            )
            (d / "linked").symlink_to(self.a, target_is_directory=True)
        self.check(3)
        (self.b / POLICY).symlink_to(self.home / "absent")
        self.check(3)

    def test_budgets(self):
        self.check(2, "budget", seconds=0)
        for limit in (float("nan"), float("inf"), -1, True):
            self.check(3, seconds=limit)
        self.check(3, unit_bytes=1)
        self.check(3, unit_bytes=0)
        change(self.doc, AUG, " " + "x" * 12000 + FIX)
        self.check(3, unit_bytes=4096)
        self.check(0, unit_bytes=20000)
        self.check(2, seconds=0)

    def test_data_quality(self):
        self.allow()
        value = self.b / "2026-11.csv"
        old = value.read_bytes()
        original_hash = hashlib.sha256(old).hexdigest()
        for raw in (
            old + old.splitlines(keepends=True)[-1],
            old.splitlines(keepends=True)[0] + old.splitlines(keepends=True)[1],
            old.replace(b",0.0,", b",,"),
            old.replace(b",0.0,", b",NaN,"),
        ):
            for d in (self.a, self.b):
                (d / value.name).write_bytes(raw)
                save(d / BRIEF, self.original.replace(original_hash, hashlib.sha256(raw).hexdigest()))
            with self.subTest(raw=raw):
                self.check(2, public=True)
        for raw in (b"bad,headers\nx,y\n", b"id,value\n1,2,3\n", b"id,value\n1,\xff\n"):
            for d in (self.a, self.b):
                (d / value.name).write_bytes(raw)
                save(d / BRIEF, self.original.replace(original_hash, hashlib.sha256(raw).hexdigest()))
            with self.subTest(raw=raw):
                self.assertIn(inspect_pair(self.a, self.b)["exit"], [2, 3])

    def test_published_plan_is_additive_and_frozen(self):
        self.allow()
        for d in (self.a, self.b):
            copy_plan(d)
        r = self.check(1, public=True)
        self.assertEqual((r["checked"], r["review"], r["calculated"], r["omitted"]), (11, 5, 8, 4))
        change(self.doc, AUG, FIX)
        r = self.check(1, public=True)
        self.assertEqual((r["omitted"], r["review"]), (4, 4))
        change(self.b / PLAN, '"rank": 165', '"rank": 167')
        self.check(2, "rules")
        (self.b / PLAN).unlink()
        self.check(2, "registry")
        for d in (self.a, self.b):
            (d / BRIEF).unlink()
            (d / POLICY).unlink()
        copy_plan(self.b)
        self.assertEqual(self.check(1)["checked"], 8)
        change(self.b / "population-47.csv", "RE,787584", "RE,787500")
        self.check(3)

    def test_changed_note_does_not_emit_a_simple_fix(self):
        self.allow()
        change(self.doc, AUG, FIX)
        for d in (self.a, self.b):
            change(
                d / BRIEF,
                "[scope]",
                'scope = {footnote = "Illustration with a revised basis"}\n\n[scope]',
            )
        r = self.check(1, public=True)
        self.assertEqual((r["review"], r["matched_update"]), (2, 0))
        self.assertEqual(
            {(a["kind"], a["line"], a["value"]) for a in r["annotations"]},
            {("scope", 3, None), ("scope", 5, None)},
        )


class Approval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.demo = Path(tmp.name) / "demo"
        cls.runs = trial(cls.demo)["runs"]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "base"
        self.head = Path(tmp.name) / "head"
        shutil.copytree(self.demo / "02-reviewed", self.base)
        shutil.copytree(self.demo / "04-repaired", self.head)

    def test_trial_series_and_no_overwrite(self):
        self.assertEqual([x["exit"] for x in self.runs], [1, 0, 1, 0])
        self.assertEqual([a["line"] for x in self.runs for a in x["annotations"]], [3, 5])
        for k, row in enumerate(self.runs):
            r = brief(self.demo / row["head"], self.head.parent / f"jobs{k}")
            self.assertEqual(r["items"]["first"]["action"], "keep")
            self.assertEqual(r["items"]["first"]["versions"], ["2026-10-15"] * 2)
            self.assertEqual(r["exit"], row["exit"])
        with self.assertRaises(Problem):
            trial(self.demo)

    def test_explicit_approval_does_not_change_the_base(self):
        config = self.base / BRIEF
        before = config.read_bytes()
        proposed = tomllib.loads(advance(self.base))
        self.assertEqual(config.read_bytes(), before)
        self.assertEqual((proposed["before"], proposed["after"]), ("2026-11-12", "2099-01-01"))
        self.assertEqual(proposed, tomllib.loads((self.head / BRIEF).read_text(encoding="utf-8")))
        self.assertEqual(inspect_pair(self.base, self.head)["exit"], 0)
        change(self.head / "2026-10.csv", "0.1", "0.0")
        self.assertEqual(inspect_pair(self.base, self.head)["exit"], 3)

    def test_metadata_and_next_bytes_are_independently_checked(self):
        for old, new in [
            ('unit = "percent"', 'unit = "things"'),
            ("Simulation only.", "Unrelated."),
            ("2099-01-01T", "2099-01-02T"),
        ]:
            with self.subTest(new=new):
                change(self.head / BRIEF, old, new)
                self.assertEqual(inspect_pair(self.base, self.head)["exit"], 2)
                change(self.head / BRIEF, new, old)
        shutil.copyfile(self.base / NEXT, self.head / NEXT)
        self.assertEqual(inspect_pair(self.base, self.head)["exit"], 2)
        (self.head / NEXT).unlink()
        change(self.head / "simulation.csv", "0.5", "0.6")
        change(self.head / DOC, "0.5%", "0.6%")
        self.assertEqual(inspect_pair(self.base, self.head)["exit"], 3)
        (self.base / NEXT).unlink()
        self.assertEqual(inspect_pair(self.base, self.head)["exit"], 2)

    def test_approval_cannot_be_proposed_or_skipped(self):
        self.assertEqual(inspect_pair(self.demo / "02-fixed", self.base)["exit"], 2)
        shutil.copyfile(self.base / BRIEF, self.head / BRIEF)
        shutil.copyfile(self.base / NEXT, self.head / NEXT)
        shutil.copyfile(self.base / DOC, self.head / DOC)
        self.assertEqual(inspect_pair(self.base, self.head)["exit"], 2)
        (self.head / "simulation.csv").unlink()
        self.assertEqual(inspect_pair(self.base, self.head)["exit"], 0)

    def test_missing_or_bad_registration(self):
        original = (self.base / NEXT).read_text(encoding="utf-8")
        for bad in (
            draft("simulation.csv", "2099-01-01", root=self.head),
            original.replace("2099", "2025"),
            original.replace("simulation.csv", "2026-11.csv"),
            original + original,
            original + "\n[claims]\n",
            original.replace('complete"', 'unknown"'),
            "",
        ):
            with self.subTest(bad=bad[:32]):
                save(self.base / NEXT, bad)
                with self.assertRaises(ValueError):
                    advance(self.base)
                self.assertEqual(inspect_pair(self.base, self.head)["exit"], 2)
