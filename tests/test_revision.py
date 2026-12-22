"""Editorial checks against independently ordered tables and malformed inputs."""

from __future__ import annotations

import csv
import hashlib
import shutil
import sqlite3
import tempfile
import tomllib
import unittest
from pathlib import Path

import reckonlint as rl
from reckonlint.feedback import render
from reckonlint.pull import BRIEF, POLICY, inspect_pair
from reckonlint.screen import render as html

ROOT = Path(__file__).resolve().parents[1]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def replace(p, old, new, count=1):
    before = p.read_text(encoding="utf-8")
    assert before.count(old) == count, old
    p.write_text(before.replace(old, new), encoding="utf-8", newline="\n")


def update(folder, change):
    p = folder / "population-47.csv"
    old = sha(p)
    p.write_text(change(p.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    replace(folder / BRIEF, old, sha(p))


def copy(folder, case):
    src = ROOT / "examples" / case
    data = tomllib.loads((src / BRIEF).read_text(encoding="utf-8"))
    folder.mkdir()
    for name in [BRIEF, "brief.md", *[s["path"] for s in data["editions"].values()]]:
        shutil.copyfile(src / name, folder / name)


class Table(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        self.base = self.tmp / "old"
        self.head = self.tmp / "new"
        self.work = self.tmp / "ledger"

    def pair(self, case="cldr", key="place"):
        copy(self.base, case)
        (self.base / POLICY).write_text(
            f'schema = "reckonlint-pr/1"\n[publish]\n{key} = {{file="brief.md",show="value"}}\n',
            encoding="utf-8",
        )
        shutil.copytree(self.base, self.head)

    def check(self, code):
        plain = inspect_pair(self.base, self.head)
        visible = inspect_pair(self.base, self.head, public=True)
        self.assertEqual(plain["exit"], code, plain)
        self.assertEqual(visible["exit"], code, visible)
        self.assertEqual(plain["annotations"], [])
        if code in (2, 3):
            self.assertFalse(visible["annotations"])
        return visible

    def test_attention_never_drops_holds_or_pretends_to_cover_a_pause(self):
        self.pair()
        partial = rl.attention(rl.brief(self.head, self.work, batches=0))
        self.assertEqual(partial["exit"], 2)
        self.assertNotIn("items", partial)
        done = rl.attention(rl.brief(self.head, self.work))
        self.assertEqual((list(done["items"]), done["checked"], done["keep"]), (["place"], 3, 2))
        replace(self.head / BRIEF, 'reuse = "permitted"', 'reuse = "unknown"')
        other = self.tmp / "unknown"
        r = rl.attention(rl.brief(self.head, other))
        self.assertEqual((r["exit"], r["hold"], len(r["items"])), (2, 3, 3))
        replace(self.head / BRIEF, 'reuse = "unknown"', 'reuse = "permitted"')
        replace(self.head / "brief.md", "place-->165", "place-->167")
        r = rl.attention(rl.brief(self.head, self.work))
        self.assertEqual((r["exit"], r["items"], r["matches_update"]), (0, {}, 1))

    def test_rank_line_repair_and_locked_quote(self):
        self.pair()
        r = self.check(1)
        self.assertEqual(r["annotations"], [dict(file="brief.md", line=3, kind="rank", value="167")])
        self.assertIn("Expected 167.", render(r)[1][0])
        result = rl.brief(self.head, self.work)
        self.assertEqual(result["items"]["then"]["action"], "keep")
        self.assertEqual(result["items"]["field"]["action"], "keep")
        self.assertEqual(result["items"]["place"]["state"], "result_changed")
        self.assertEqual(rl.verify(self.work, result["job"], rebuild=True)["claims_compared"], 3)
        fix = self.head / "brief.md"
        replace(fix, "place-->165", "place-->167")
        self.assertEqual(self.check(0)["matched_update"], 1)
        self.assertEqual(rl.brief(self.head, self.work, strict=True)["exit"], 1)
        self.assertEqual(rl.brief(self.head, self.work, full=True)["exit"], 0)
        replace(fix, "then-->165", "then-->167")
        self.check(1)
        replace(self.head / BRIEF, "competition", "dense", 2)
        self.check(2)

    def test_census_value_crossing_with_stable_rank(self):
        self.pair("census", "count")
        for tag, n in (("2025", 20002427), ("2026", 19947809)):
            with (self.head / f"v{tag}.csv").open(encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            values = {r["id"]: int(r["value"]) for r in rows}
            self.assertEqual((len(rows), len(values), values["36"]), (50, 50, n))
            self.assertFalse({"11", "72"} & values.keys())
            self.assertEqual(sorted(values, key=values.get, reverse=True)[3], "36")
            self.assertEqual(list(values.values()).count(n), 1)
        plan = rl.compile_brief(self.head)
        plan["claims"].append(
            dict(
                id="threshold",
                op="threshold",
                limit="20000000",
                cmp=">=",
                select={"source": "live", "ids": ["36"]},
                expected=True,
            )
        )
        result = rl.run(plan, self.work, root=self.head)
        rows = {r["id"]: r for r in rl.results(self.work, result["job"])}
        self.assertIs(rows["threshold"]["before"]["value"], True)
        self.assertIs(rows["threshold"]["after"]["value"], False)
        self.assertEqual(rows["place"]["state"], "unchanged")
        self.assertEqual(rows["then"]["state"], "unchanged")
        self.assertEqual(result["review"], 2)
        self.assertEqual(self.check(1)["annotations"][0]["value"], "19947809")
        replace(self.head / "brief.md", "count-->20002427", "count-->19947809")
        self.check(0)

    def test_short_export_holds_even_if_rank_literal_is_right(self):
        self.pair()
        replace(self.head / "brief.md", "place-->165", "place-->167")
        for root in [self.base, self.head]:
            update(
                root,
                lambda x: (
                    "\n".join(row for row in x.splitlines() if not row.startswith("AC,")) + "\n"
                ),
            )
        self.check(2)
        r = rl.brief(self.head, self.work)
        self.assertEqual(r["items"]["place"]["action"], "hold")
        self.assertIn("after:main:population_size_mismatch", r["items"]["place"]["reasons"])
        self.assertEqual(r["items"]["then"]["action"], "keep")
        p = self.tmp / "index.html"
        html(self.work, r["job"], p, lang="ja", article=r)
        self.assertIn("順位表の件数", p.read_text(encoding="utf-8"))

    def test_new_peer_does_not_disappear_behind_a_matching_edit(self):
        self.pair()
        replace(self.head / "brief.md", "place-->165", "place-->167")
        for root in [self.base, self.head]:
            update(
                root,
                lambda s: (
                    s.replace("AC,940,", "ZZTEST,940,")
                    if "AC,940," in s
                    else s.replace("\nAC,", "\nZZTEST,")
                ),
            )
        self.assertEqual(self.check(1)["annotations"][0]["kind"], "membership")

    def test_changed_tie_count_requires_review_even_if_the_position_matches(self):
        self.pair()
        for root in [self.base, self.head]:

            def tie(s):
                return (
                    "\n".join(
                        "AC,787584,synthetic" if row.startswith("AC,") else row
                        for row in s.splitlines()
                    )
                    + "\n"
                )

            update(root, tie)
        replace(self.head / "brief.md", "place-->165", "place-->167")
        a = self.check(1)["annotations"][0]
        self.assertEqual((a["kind"], a["value"]), ("tie", None))
        r = rl.brief(self.head, self.work)
        self.assertEqual(r["items"]["place"]["tied"], {"before": 1, "after": 2})
        self.assertEqual(r["items"]["then"]["action"], "keep")

    def test_same_cells_different_note_and_bad_sizes(self):
        self.pair()
        for root in [self.base, self.head]:
            with (root / BRIEF).open("a", encoding="utf-8") as out:
                out.write('scope = { footnote = "revised applicability" }\n')
        replace(self.head / "brief.md", "place-->165", "place-->167")
        self.assertEqual(self.check(1)["annotations"][0]["kind"], "scope")
        for bad in ("-1", "true", "1.5", '""'):
            reg = self.head / BRIEF
            replace(reg, "size = 258", "size = " + bad, 2)
            with self.assertRaises(rl.Problem):
                rl.compile_brief(self.head)
            replace(reg, "size = " + bad, "size = 258", 2)
        plan = rl.compile_brief(self.head)
        plan["claims"][-1]["expected_size"] = 1
        with self.assertRaises(rl.Problem):
            rl.validate(plan)

    def test_rank_int_invalid_and_sha_required(self):
        self.pair()
        for text in ("+167", "0167", "167.0", "-2", "0"):
            replace(self.head / "brief.md", "place-->165", "place-->" + text)
            with self.assertRaises(rl.Problem):
                rl.compile_brief(self.head)
            replace(self.head / "brief.md", "place-->" + text, "place-->165")
        replace(self.head / BRIEF, "sha256 = ", "# sha256 = ", 2)
        with self.assertRaises(rl.Problem):
            rl.compile_brief(self.head)

    def test_different_size_is_part_of_calculation_identity(self):
        self.pair()
        plan = rl.compile_brief(self.head)
        c = plan["claims"][0]
        c["previous"] = {
            k: v
            for k, v in c.items()
            if k in ("select", "target", "ties", "requires", "expected_size", "op")
        }
        c["previous"]["expected_size"] = 257
        r = rl.run(plan, self.work, root=self.head)
        self.assertEqual(r["unknown"], 1)
        old = c.pop("previous")
        r = rl.run(plan, self.work, root=self.head)
        self.assertFalse(r["unknown"])
        c["expected_size"] = old["expected_size"]
        r = rl.run(plan, self.work, root=self.head)
        self.assertEqual(r["unknown"], 1)
        self.assertEqual(rl.verify(self.work, r["job"], rebuild=True)["claims_compared"], 3)


class Format(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.w = Path(t.name) / "ledger"
        self.base = Path(t.name) / "base"
        self.head = Path(t.name) / "head"
        rl.init_brief(self.base)
        replace(self.base / "brief.md", "aug-->+0.1%", "aug-->0.0%")
        shutil.copytree(self.base, self.head)

    def test_alias_cannot_fall_back_to_an_unreviewed_column(self):
        for folder in (self.base, self.head):
            replace(folder / BRIEF, "schema =", 'columns = { approved_metric = "value" }\nschema =')
        self.assertEqual(inspect_pair(self.base, self.head)["exit"], 3)
        with self.assertRaisesRegex(rl.Problem, "missing a mapped"):
            rl.brief(self.head, self.w)

    def test_csv_quoted_newlines_and_escaped_quotes(self):
        for folder in (self.base, self.head):
            source = folder / "2026-11.csv"
            old = sha(source)
            source.write_bytes(b'id,value,loc\r\n2026-07,0.4,"a""b,\r\nC"\r\n2026-08,0.0,tail\r\n')
            replace(folder / BRIEF, old, sha(source))
        self.assertEqual(inspect_pair(self.base, self.head)["exit"], 0)
        for folder in (self.base, self.head):
            source = folder / "2026-11.csv"
            old = sha(source)
            replace(source, "tail", 'ta"il')
            replace(folder / BRIEF, old, sha(source))
        self.assertEqual(inspect_pair(self.base, self.head)["exit"], 3)

    def test_legacy_cache_revalidated_on_resume_or_run(self):
        r = rl.brief(self.head, self.w)
        for resume in (True, False):
            with sqlite3.connect(self.w / "journal.db") as db:
                db.execute("DROP TABLE csv_profile_1")
            db.close()
            if resume:
                self.assertEqual(rl.resume(self.w, r["job"])["phase"], "done")
            else:
                self.assertEqual(rl.brief(self.head, self.w)["exit"], 0)
            self.assertEqual(rl.verify(self.w, r["job"], rebuild=True)["claims_compared"], 3)

    def test_adjacent_spans_cannot_spell_a_different_number(self):
        doc = self.head / "brief.md"
        replace(doc, "aug-->0.0%<!--/rl-->", "aug-->0.0%<!--/rl--><!--inline-->5")
        self.assertEqual(inspect_pair(self.base, self.head)["exit"], 3)
        with self.assertRaises(rl.Problem):
            rl.compile_brief(self.head)

    def test_shared_prose_contract(self):
        text = self.head / "brief.md"
        original = text.read_text(encoding="utf-8")
        mark = "<!--rl:aug-->0.0%<!--/rl-->"
        for left, right in (
            ("<pre>\n", "\n</pre>"),
            ("<pre>", "</pre>"),
            ("\x60", "\x60"),
            ("<!-- ", " -->"),
            ("＋", ""),
            ("&#43;", ""),
            ("", "&#x25;"),
            ("", "\\%"),
            ("", "&percnt;"),
            ("", "１"),
        ):
            text.write_text(original.replace(mark, left + mark + right), encoding="utf-8")
            with self.assertRaises(rl.Problem):
                rl.compile_brief(self.head)
            self.assertEqual(inspect_pair(self.base, self.head)["exit"], 3)
