import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.source_guard import audit, inspect_bytes


class Guard(unittest.TestCase):
    def test_indicators_and_control(self):
        for marker in [
            "ghp_" + "z" * 36,
            "sk-" + "x" * 30,
            "-----BEGIN " + "PRIVATE KEY-----",
            "/home/" + "test-user/secret",
            "file_" + "3" * 32,
            "fake@" + "private.invalid",
            "Authorization" + ": Bearer " + "q" * 32,
        ]:
            self.assertTrue(inspect_bytes("sample.md", marker.encode()))
        self.assertFalse(inspect_bytes("example.md", b"an invented sentence"))
        self.assertTrue(inspect_bytes("journal.db", b""))
        self.assertTrue(inspect_bytes("x.txt", b"\x00test"))

    def test_allowlist_excludes_unexpected_files(self):
        with TemporaryDirectory() as d:
            path = Path(d)
            (path / "release-files.txt").write_text("release-files.txt\nREADME.md\n")
            (path / "README.md").write_text("sample")
            self.assertFalse(audit(path)["findings"])
            (path / "notes").write_text("must not ship")
            self.assertEqual(audit(path)["findings"], {"unlisted": 1})
