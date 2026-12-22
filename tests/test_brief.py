"""Publication decisions over real UK series, plus deliberately corrupted fixtures."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import reckonlint as rl
from reckonlint.brief import summary_text
from reckonlint.screen import render


class BriefTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.d = self.base / "story"
        rl.init_brief(self.d)
        self.w = self.base / "ledger"
        self.toml = self.d / "reckonlint.toml"
        self.md = self.d / "brief.md"
        self.old = self.d / "2026-10.csv"
        self.new = self.d / "2026-11.csv"

    def replace(self, p, a, b, n=1):
        s = p.read_text(encoding="utf-8")
        self.assertIn(a, s)
        p.write_text(s.replace(a, b, n), encoding="utf-8")

    def correct(self):
        self.replace(self.md, "+0.1%", "0.0%")

    def check(self, **kw):
        return rl.brief(self.d, self.w, **kw)

    def refresh(self, path, fn):
        # Explicit test-only re-seal for intentionally modified data.
        old = path.read_bytes()
        data = fn(old)
        path.write_bytes(data)
        self.replace(self.toml, hashlib.sha256(old).hexdigest(), hashlib.sha256(data).hexdigest())

    def unavailable(self, state="unavailable"):
        raw = self.toml.read_text(encoding="utf-8")
        raw, n = re.subn(r'path = "2026-11.csv"\nsha256 = "[a-f0-9]+"\n', f'state = "{state}"\n', raw)
        self.assertEqual(n, 1)
        self.toml.write_text(raw, encoding="utf-8")

    def test_actual_months_only_one_output(self):
        result = self.check()
        self.assertEqual(
            (1, 1, 2, 0), (result["exit"], result["review"], result["keep"], result["hold"])
        )
        self.assertEqual(len(result["article_sha256"]), 1)
        self.assertEqual(
            result["article_sha256"]["brief.md"], hashlib.sha256(self.md.read_bytes()).hexdigest()
        )
        self.assertEqual(
            {k: (v["before"], v["after"], v["action"]) for k, v in result["items"].items()},
            {
                "aug": ("+0.1%", "0.0%", "review"),
                "first": ("+0.1%", "+0.1%", "keep"),
                "jul": ("+0.4%", "+0.4%", "keep"),
            },
        )
        self.assertEqual(result["items"]["first"]["versions"], ["2026-10-15"] * 2)
        job = result["job"]
        self.assertEqual([x["output"] for x in rl.impact(self.w, job)], ["brief.md#L3"])
        self.assertEqual(result["items"], rl.brief(self.toml, self.base / "cold", full=True)["items"])
        self.assertEqual(rl.verify(self.w, job, rebuild=True)["claims_compared"], 3)
        traces = [x for x in rl.trace(self.w, job, "first") if x["kind"] == "record"]
        self.assertEqual(
            {x["raw_sha256"] for x in traces}, {hashlib.sha256(self.old.read_bytes()).hexdigest()}
        )
        self.assertEqual({x["key"] for x in traces}, {"2026-08"})
        self.assertTrue(all("location" in x for x in traces))

    def test_fix_preserves_change_history_and_replay_guard(self):
        old = self.check()
        self.correct()
        fixed = self.check()
        self.assertEqual((fixed["exit"], fixed["changes"], fixed["matches_update"]), (0, 1, 1))
        self.assertEqual(fixed["items"]["aug"]["state"], "result_changed")
        strict = self.check(strict=True)
        self.assertEqual(strict["exit"], 1)
        self.assertEqual(strict["job"], fixed["job"])
        self.assertNotEqual(old["job"], fixed["job"])
        self.replace(self.md, "0.0%", "+0.1%")
        replay = self.check()
        self.assertEqual(replay["exit"], 2)
        self.assertNotIn("items", replay)

    def test_unsupported_version_and_scope_hold(self):
        self.replace(self.toml, 'edition = "2026-10-15"', 'edition = "2026-08-30"')
        with self.assertRaisesRegex(rl.Problem, "unknown edition"):
            self.check()
        self.replace(self.toml, 'edition = "2026-08-30"', 'edition = "2026-10-15"')
        self.replace(self.toml, 'unit = "percent"', "")
        self.assertEqual(self.check()["hold"], 3)

    def test_no_false_clear_for_stale_and_miscited_value(self):
        self.replace(self.md, "+0.1%", "+9.9%", 2)
        r = self.check()
        self.assertEqual(r["review"], 2)
        self.assertEqual(r["items"]["first"]["state"], "review_required")
        self.assertEqual(r["items"]["aug"]["action"], "review")

    def test_accidental_binding_to_latest_has_real_cost(self):
        self.replace(self.toml, 'edition = "2026-10-15"', 'edition = "latest"')
        r = self.check()
        self.assertEqual(
            {k for k, v in r["items"].items() if v["action"] == "review"}, {"aug", "first"}
        )

    def test_pinned_bytes_not_trusted_by_name(self):
        self.replace(self.old, "0.1", "1.1")
        with self.assertRaises(rl.Problem):
            self.check()
        self.toml.write_text(
            re.sub('sha256 = "[a-f0-9]+"\\n', "", self.toml.read_text(encoding="utf-8"), count=1),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(rl.Problem, "fixed edition"):
            self.check()

    def test_subsequent_release_keeps_first_quote_frozen(self):
        self.correct()
        self.check()
        self.replace(self.toml, 'before = "2026-10-15"', 'before = "2026-11-12"')
        self.replace(self.toml, 'after = "2026-11-12"', 'after = "2026-12-11"')
        s = self.toml.read_text(encoding="utf-8")
        part = s.partition("[editions.2026-11-12]")[2].partition("[scope]")[0]
        self.toml.write_text(
            s + "\n[editions.2026-12-11]" + part.replace("september2026", "synthetic-unchanged"),
            encoding="utf-8",
        )
        out = self.check()
        self.assertEqual(out["keep"], 3)
        self.assertEqual(out["items"]["first"]["versions"], ["2026-10-15"] * 2)

    def test_never_treat_missing_as_zero(self):
        self.correct()
        self.refresh(self.new, lambda x: x.replace(b"0.0,", b","))
        out = self.check()
        self.assertEqual((out["hold"], out["exit"]), (1, 2))
        self.assertIsNone(out["items"]["aug"]["after"])

    def test_partial_and_missing_sources(self):
        self.unavailable()
        r = self.check()
        self.assertEqual((r["exit"], r["hold"], r["keep"]), (2, 2, 1))
        self.assertEqual(r["items"]["aug"]["state"], "source_unavailable")

    def test_withdrawal_works_without_retaining_or_emitting_article(self):
        self.check()
        self.unavailable("withdrawn")
        # Files have left the project. Do not open them.
        for p in (self.md, self.old, self.new):
            p.rename(p.with_suffix(".removed"))
        r = self.check()
        self.assertEqual(r["exit"], 2)
        self.assertTrue(r["withdrawn"])
        self.assertNotIn("items", r)
        self.assertNotIn("0.1%", summary_text(r))
        restored = self.base / "restored"
        rl.init_brief(restored)
        with self.assertRaisesRegex(rl.Problem, "withdrawn"):
            rl.brief(restored, self.w)

    def test_article_edits_cannot_hide_a_definition_change(self):
        self.correct()
        self.replace(
            self.toml,
            "[editions.2026-11-12]",
            '[editions.2026-11-12]\nscope = {footnote="Synthetic definition change"}',
        )
        out = self.check()
        self.assertEqual(out["review"], 2)
        self.assertEqual(out["items"]["aug"]["state"], "scope_or_definition_changed")
        self.assertEqual(out["items"]["first"]["action"], "keep")

    def test_only_one_claim_depends_on_a_footnote(self):
        self.correct()
        self.replace(self.toml, 'row = "2026-07"', 'row = "2026-07", requires = ["note"]')
        self.refresh(self.old, lambda x: x + b"note,first run,rule\n")
        self.refresh(self.new, lambda x: x + b"note,best run,rule\n")
        out = self.check()
        self.assertEqual(out["review"], 1)
        self.assertEqual(out["items"]["jul"]["state"], "scope_or_definition_changed")
        self.assertEqual(out["items"]["aug"]["action"], "matches_update")

    def test_pause_with_checked_ledger_and_restart(self):
        paused = self.check(batches=0)
        self.assertEqual(paused["exit"], 2)
        self.assertNotIn("items", paused)
        out = self.check()
        self.assertEqual(paused["job"], out["job"])
        self.assertEqual(out["exit"], 1)
        target = self.base / "backup"
        rl.backup(self.w, target)
        self.assertEqual(rl.brief(self.d, target), out)

    def test_paths_and_bad_config(self):
        with self.assertRaises(rl.Problem):
            rl.init_brief(self.d)
        for a, b in [
            ('article = "brief.md"', 'article = "../elsewhere.md"'),
            ('"2026-11-12"', '"2025-11-12"'),
            ("origin =", "bad ="),
            ('suffix = "%"', 'suffix = "kg"'),
            ('suffix = "%"', 'suffix = "%"\nsuffix="%"'),
        ]:
            with self.subTest(value=b):
                self.replace(self.toml, a, b)
                with self.assertRaises(rl.Problem):
                    self.check()
                self.replace(self.toml, b, a)
        with self.assertRaisesRegex(rl.Problem, "article line"):
            self.check(unit_bytes=5)
        if os.name == "posix":
            self.md.rename(self.d / "original.md")
            self.md.symlink_to("original.md")
            with self.assertRaisesRegex(rl.Problem, "symlink"):
                self.check()

    def test_missing_duplicate_extra_nested_unit_partial_and_controls(self):
        original = self.md.read_text(encoding="utf-8")
        mark = "<!--rl:aug-->+0.1%<!--/rl-->"
        for bad in [
            "",
            "-",
            "<!--rl:aug-->+0.1%",
            mark + " " + mark,
            mark + " " + mark.replace("aug", "extra"),
            mark.replace("0.1%", "0.1"),
            mark.replace("0.1%", "1e-1%"),
            mark.replace("0.1%", "０.１%"),
            mark.replace("0.1%", mark),
            mark + "%",
            "−" + mark,
            "1" + mark,
            "1," + mark,
            "1e" + mark,
            "-" + mark,
            mark + "2",
        ]:
            with self.subTest(bad=bad):
                self.md.write_text(original.replace(mark, bad), encoding="utf-8")
                with self.assertRaises(rl.Problem):
                    self.check()

    def test_multiple_articles_with_dynamic_lines(self):
        lines = self.md.read_text(encoding="utf-8").splitlines()
        q = self.d / "archive.md"
        q.write_text("\n" + lines.pop(3), encoding="utf-8")
        self.md.write_text("\n".join(lines), encoding="utf-8")
        self.replace(self.toml, "first = {", 'first = { article="archive.md",')
        r = self.check()
        self.assertEqual(r["items"]["first"]["line"], 2)
        self.assertEqual(r["items"]["jul"]["line"], 4)
        self.assertEqual(set(r["article_sha256"]), {"archive.md", "brief.md"})

    def test_percent_does_not_certify_a_different_unit(self):
        self.correct()
        self.replace(self.toml, 'unit = "percent"', 'unit = "percentage points"')
        with self.assertRaisesRegex(rl.Problem, "percent"):
            self.check()
        self.replace(self.toml, 'unit = "percentage points"', 'unit = "percent"')
        self.replace(
            self.toml,
            "[editions.2026-11-12]",
            '[editions.2026-11-12]\nscope = {unit="dollars"}',
        )
        with self.assertRaisesRegex(rl.Problem, "percent"):
            self.check()

    def test_no_automatic_rounding(self):
        self.correct()
        self.refresh(self.new, lambda x: x.replace(b"0.0,", b"-0.00001,"))
        item = self.check()["items"]["aug"]
        self.assertEqual(item["after"], "-0.00001%")
        self.assertEqual(item["action"], "review")

    def test_html_gates_escape_untrusted_titles(self):
        self.replace(self.toml, "August, updated estimate", "<script>test</script>")
        self.correct()
        r = self.check()
        html = self.base / "results.html"
        self.assertEqual(render(self.w, r["job"], html, article=r, page_size=2), 2)
        s = html.read_text(encoding="utf-8")
        self.assertIn("Matches update", s)
        self.assertIn("brief.md#L3", s)
        self.assertNotIn("<script>", s)
        self.assertIn("&lt;script&gt;", s)
        with self.assertRaises(rl.Problem):
            render(self.w, r["job"], html, article=r)

    def test_cli_default_work_and_counts(self):
        root = Path(__file__).resolve().parents[1]

        def call(code, *args):
            p = subprocess.run(
                [sys.executable, "-B", "-m", "reckonlint", "brief", str(self.d), *args],
                cwd=root,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(p.returncode, code, p.stderr)
            return p.stdout + p.stderr

        text = call(1, "--text")
        self.assertIn("brief.md#L3", text)
        self.assertIn("0.0%", text)
        data = call(1, "--counts")
        self.assertEqual(json.loads(data)["review"], 1)
        for x in ("brief.md", "0.1%", "uk-gdp", "2026-08"):
            self.assertNotIn(x, data)
        self.correct()
        self.assertEqual(json.loads(call(0))["matches_update"], 1)
        self.assertEqual(json.loads(call(1, "--strict"))["review"], 1)
        self.replace(self.md, "rl:aug", "rl:shouldstayprivate")
        bad = call(3, "--counts")
        self.assertNotIn("shouldstayprivate", bad)
        self.assertNotIn("aug", bad)
