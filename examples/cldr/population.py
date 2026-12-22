"""Verify the CSV projections using local copies of both upstream JSON blobs.

Usage: python population.py territoryInfo-45.json territoryInfo-47.json
The script never fetches anything or overwrites the examples.
"""

import csv
import hashlib
import io
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parent


def project(raw):
    rows = json.loads(raw)["supplemental"]["territoryInfo"]
    output = io.StringIO()
    w = csv.writer(output, lineterminator="\n")
    w.writerow(["id", "value", "loc"])
    for k, row in sorted(rows.items()):
        v = row["_population"]
        if not (k.isalnum() and v.isdigit()):
            raise ValueError("inspect unfamiliar field")
        w.writerow([k, v, "/supplemental/territoryInfo/" + k + "/_population"])
    return output.getvalue().encode()


def verify(paths):
    refs = json.loads((root / "population-sources.json").read_bytes())
    for name, path in zip(sorted(refs), paths, strict=True):
        data = Path(path).read_bytes()
        if hashlib.sha256(data).hexdigest() != refs[name]["sha256"]:
            raise ValueError("different upstream object")
        if project(data) != (root / name).read_bytes():
            raise ValueError("extraction mismatch")
        print(name, "matches")


if __name__ == "__main__":
    verify(sys.argv[1:])
