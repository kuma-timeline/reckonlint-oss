"""Inspect local staging and tamper protection without using a remote runner."""

from __future__ import annotations

import hashlib
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.prepare_ci import NAME, stage


class Staging(unittest.TestCase):
    def test_contents_and_refusals(self):
        with TemporaryDirectory() as d:
            home = Path(d)
            wheel = home / NAME
            # Never executed. A local staging test, separate from a real wheel installation.
            wheel.write_bytes(b"fixture")
            expected = hashlib.sha256(wheel.read_bytes()).hexdigest()
            dest = home / "output"
            with self.assertRaises(ValueError):
                stage(wheel, "f" * 64, dest)
            self.assertFalse(dest.exists())
            stage(wheel, expected, dest)
            with self.assertRaises(FileExistsError):
                stage(wheel, expected, dest)
            file = dest / ".github/workflows/reckonlint.yml"
            s = file.read_text(encoding="utf8")
            self.assertEqual((dest / "tooling/reckonlint" / NAME).read_bytes(), wheel.read_bytes())
            self.assertIn(expected, s)
            self.assertNotIn("__PIN_", s)
            self.assertNotIn("pull_request_target", s)
            self.assertNotIn("secrets.", s)
            self.assertNotIn("contents: write", s)
            self.assertIn("pull_request.base.sha", s)
            self.assertIn("pull_request.head.sha", s)
            self.assertIn("-IB -m reckonlint pr trusted incoming --github --counts", s)
            for danger in (
                "continue-on-error",
                "paths:",
                "paths-ignore:",
                "upload-artifact",
                "--public",
                "cache:",
                "github.event.pull_request.title",
            ):
                self.assertNotIn(danger, s)
            self.assertIn("sha256sum --check --strict --status", s)
            self.assertIn("timeout --kill-after", s)
            self.assertIn("ulimit -v", s)
            self.assertIn("--no-cache-dir", s)
            self.assertIn("contents: read", s)
            self.assertIn("--counts", s)
            self.assertEqual(s.count("persist-credentials: false"), 2)
            refs = re.findall(r"uses: (\S+)", s)
            self.assertTrue(refs)
            for action in refs:
                self.assertRegex(action, r"^actions/[a-z-]+@[0-9a-f]{40}$")
