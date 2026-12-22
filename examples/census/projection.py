"""Rebuild the included 50-state projections from two local Census downloads."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
from pathlib import Path

ORIGINAL = {
    "2025": "92188e29cb0a67dcf95afa7d6c47359409782f086478b70ea4128eb70e223ca9",
    "2026": "cacbfeec147ad84e830597f231ded7dfce786e671deb5fa7372be3463ab08aec",
}
STATES = """01 02 04 05 06 08 09 10 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33
34 35 36 37 38 39 40 41 42 44 45 46 47 48 49 50 51 53 54 55 56""".split()


def projection(path, year):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ORIGINAL[year]:
        raise ValueError("Download differs from the cited edition. Review it separately.")
    table = {}
    for record in csv.DictReader(io.StringIO(raw.decode("latin-1")), strict=True):
        key = record["STATE"]
        if record["SUMLEV"] == "040" and key in STATES:
            if key in table or (key == "36" and record["NAME"] != "New York"):
                raise ValueError("Unexpected state identity")
            table[key] = int(record["POPESTIMATE2025"])
    if sorted(table) != STATES:
        raise ValueError("Incomplete state roster")
    return (
        "id,value,loc\n"
        + "".join(f"{key},{table[key]},SUMLEV=040 STATE={key} POPESTIMATE2025\n" for key in STATES)
    ).encode()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory", type=Path)
    folder = ap.parse_args().directory
    for tag in ORIGINAL:
        path = folder / f"NST-EST{tag}-ALLDATA.csv"
        expected = Path(__file__).with_name(f"v{tag}.csv").read_bytes()
        if projection(path, tag) != expected:
            raise SystemExit("Projection mismatch")
        print(f"Vintage {tag} · 50 state fields verified")
