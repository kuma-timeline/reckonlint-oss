import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.check_stdlib import ROOT, bindings, catalog, fingerprint, inspect, source


class Catalog(unittest.TestCase):
    def test_local_imports_match_the_running_catalog(self):
        snapshot = catalog()
        files = list((ROOT / "reckonlint").rglob("*.py"))
        roots = {r["select"]["ids"][0] for r in bindings(files)}
        self.assertIn("sqlite3", roots)
        self.assertFalse(roots - set(snapshot["names"]))
        r = inspect(files, snapshot, snapshot)
        self.assertEqual((r["review"], r["unknown"], r["checked"]), (0, 0, len(roots)))

    def test_retired_root_keeps_all_affected_lines_and_control(self):
        before = catalog()
        old = sorted(set(before["names"]) | {"retired_example"})
        before.update(names=old, sha256=fingerprint(old), python="older-example")
        with TemporaryDirectory() as d:
            p = Path(d) / "manual.py"
            p.write_text(
                "from sqlite3 import connect\nfrom . import local\nimport retired_example as x\nfrom retired_example.part import y\nraise Exception('never execute')\n"
            )
            r = inspect([p], before, catalog())
            self.assertEqual(
                (r["changed_names"], r["review"], r["unknown"], r["checked"]), (1, 1, 0, 2)
            )
            self.assertEqual(
                {item["output"] for item in r["affected"]}, {"manual.py#L3", "manual.py#L4"}
            )
            self.assertEqual({item["claim"] for item in r["affected"]}, {"stdlib-retired_example"})

    def test_incomplete_local_file_fails(self):
        snapshot = catalog()
        snapshot["names"].pop()
        with self.assertRaises(ValueError):
            source(snapshot)
        with TemporaryDirectory() as d:
            p = Path(d) / "relative.py"
            p.write_text("from . import only\n")
            with self.assertRaises(ValueError):
                bindings([p])
