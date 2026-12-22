"""Pinned Unicode resources. The independent oracle reads literal maps with json."""

import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from reckonlint import results, run, trace, verify

FIXTURES = Path(__file__).resolve().parents[1] / "examples" / "cldr"


class RealData(unittest.TestCase):
    def test_blob_identity_and_independent_oracle(self):
        files = json.loads((FIXTURES / "sources.json").read_bytes())
        self.assertEqual(len(files), 6)
        for name, info in files.items():
            data = (FIXTURES / name).read_bytes()
            blob = hashlib.sha1(
                f"blob {len(data)}\0".encode() + data, usedforsecurity=False
            ).hexdigest()
            self.assertEqual(blob, info["blob"])
        with TemporaryDirectory() as d:
            result = run(FIXTURES / "plan.json", d, batch=31)
            self.assertEqual(result["states"], {"unchanged": 3, "result_changed": 6})
            self.assertEqual(result["after_reused"], 3)
            self.assertEqual(result["changed_keys"], 11)
            checks = {x["id"]: x for x in results(d, result["job"])}

            def values(key):
                return tuple(checks[key][s]["value"] for s in ("before", "after"))

            spec = {
                "ja": (311, 310, "IO-alt-biot", "日本"),
                "en": (315, 316, "CC-alt-short", "Japan"),
                "zh": (310, 303, "GB-alt-short", "日本"),
            }
            changed = set()
            for language, (old, new, code, japan) in spec.items():
                left, right = [
                    json.loads((FIXTURES / f"{language}-{version}.json").read_bytes())["main"][
                        language
                    ]["localeDisplayNames"]["territories"]
                    for version in (45, 47)
                ]
                self.assertEqual((len(left), len(right)), (old, new))
                self.assertEqual(values(language + "-count"), (str(old), str(new)))
                self.assertEqual(values(language + "-alt"), (code not in left, code not in right))
                self.assertEqual(values(language + "-jp"), (japan, japan))
                self.assertEqual((left["JP"], right["JP"]), (japan, japan))
                keys = {k for k in left.keys() | right.keys() if left.get(k) != right.get(k)}
                changed.update((language, k) for k in keys)
                seen = {
                    x["key"]
                    for x in trace(d, result["job"], language + "-count", changes=True)
                    if "key" in x
                }
                self.assertEqual(seen, keys)
            self.assertEqual(len(changed), 11)
            self.assertEqual(verify(d, result["job"], rebuild=True)["claims_compared"], 9)
