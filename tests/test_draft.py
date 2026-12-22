"""Registration is explicit. A draft can never certify its own coverage."""

import json
import os
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import reckonlint as rl
from reckonlint.contract import META


class DraftTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "values.csv").write_text("Name,Metric\nA.1,12.12\nB,2\n", encoding="utf8")
        (self.root / "brief.md").write_text(
            "変化 <!--rl:A.1-->12.12%<!--/rl--> 旧値 <!--rl:B-->2%<!--/rl-->", encoding="utf8"
        )

    def make(self, **options):
        return rl.draft("values.csv", "2026-01-01", root=self.root, **options)

    def test_only_a_human_can_supply_the_basis(self):
        draft = self.make(article="brief.md", id_column="Name", value_column="Metric", percent=True)
        parsed = tomllib.loads(draft)
        self.assertEqual(list(parsed["claims"]), ["A.1", "B"])
        self.assertEqual(parsed["rights"]["reuse"], "unknown")
        config = self.root / "reckonlint.toml"
        config.write_text(draft, encoding="utf8")
        r = rl.brief(self.root, self.root / "first")
        self.assertEqual((r["exit"], r["hold"]), (2, 2))
        certified = (
            draft.replace('completeness = "unknown"', 'completeness = "complete"')
            .replace('# evidence = ""', 'evidence = "Reconciled two invented rows."')
            .replace('reuse = "unknown"', 'reuse = "local"')
        )
        for key in META:
            unit_or_label = "percent" if key == "unit" else "declared synthetic " + key
            certified = certified.replace(f'# {key} = ""', f'{key} = "{unit_or_label}"')
        config.write_text(certified, encoding="utf8")
        self.assertEqual(rl.brief(self.root, self.root / "first")["exit"], 0)

    def test_single_edition(self):
        parsed = tomllib.loads(self.make())
        self.assertEqual(list(parsed), ["editions"])
        self.assertEqual(parsed["editions"]["2026-01-01"]["completeness"], "unknown")

    def test_bad_settings(self):
        for opt in (
            {"project": "test"},
            {"article": "brief.md"},
            {"article": "brief.md", "percent": True, "id_column": "value"},
            {"article": "../outside.md"},
            {"article": "values.csv"},
        ):
            with self.subTest(opt=opt):
                with self.assertRaises(rl.Problem):
                    self.make(**opt)

    def test_cli_creates_private_config_once_then_appends_edition_by_stdout(self):
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))

        def invoke(code, *args):
            p = subprocess.run(
                [sys.executable, "-B", "-m", "reckonlint", *args],
                env=env,
                cwd=self.root,
                capture_output=True,
            )
            self.assertEqual(p.returncode, code, p.stderr)
            return p.stdout.decode("utf-8")

        args = [
            "draft",
            "values.csv",
            "--article",
            "brief.md",
            "--date",
            "2026-01-31",
            "--id-column",
            "Name",
            "--value-column",
            "Metric",
            "--percent",
            "--out",
            "reckonlint.toml",
        ]
        result = json.loads(invoke(0, *args))
        self.assertTrue(result["check_required"])
        p = self.root / result["created"]
        original = p.read_bytes()
        self.assertNotIn(b"\r", original)
        if os.name == "posix":
            self.assertFalse(p.stat().st_mode & 0o077)
        cfg = tomllib.loads(original.decode("utf-8"))
        self.assertEqual(cfg["claims"]["A.1"]["row"], "A.1")
        self.assertEqual(json.loads(invoke(2, "brief"))["hold"], 2)
        invoke(3, *args)
        self.assertEqual(p.read_bytes(), original)
        table = invoke(0, "draft", "values.csv", "--date", "2026-02-28")
        new = tomllib.loads(original.decode("utf-8") + table)
        self.assertEqual(list(new["editions"]), ["2026-01-31", "2026-02-28"])
        self.assertEqual(p.read_bytes(), original)
