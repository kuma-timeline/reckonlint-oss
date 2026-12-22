"""Reference for three reviewed, flat, complete examples only. No ReckonLint imports.

A maintainable alternative for a fixed export and hand-reviewed inputs.
It assumes plain markers, known schemas, unique peers or an exact tie count,
constant definitions and rosters, and a trusted registry. Never run it on a PR.
"""

import csv
import hashlib
import io
import re
import tomllib
from decimal import Decimal
from pathlib import Path


def number(s):
    return format(Decimal(s.removesuffix("%")).normalize(), "f")


def check(root):
    folder = Path(root)
    cfg = tomllib.loads((folder / "reckonlint.toml").read_text(encoding="utf-8"))
    data = {}
    if cfg["rights"]["reuse"] != "permitted":
        raise ValueError("unreviewed")
    for day, s in cfg["editions"].items():
        if s["completeness"] != "complete" or s.get("scope") or not s["evidence"]:
            raise ValueError("outside fixture profile")
        raw = (folder / s["path"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != s["sha256"]:
            raise ValueError("unexpected digest")
        rows = list(csv.DictReader(io.StringIO(raw.decode()), strict=True))
        values = {r["id"]: Decimal(r["value"]) for r in rows}
        if len(rows) != len(values) or not all(v.is_finite() for v in values.values()):
            raise ValueError("unusable table")
        data[day] = values
    lines = (folder / cfg["article"]).read_text(encoding="utf-8").splitlines()
    results = {}
    for line_no, line in enumerate(lines, 1):
        for name, literal in re.findall(r"<!--rl:([\w.-]+)-->([^<]+)<!--/rl-->", line):
            rule = cfg["claims"][name]
            if name in results or rule.get("requires") or rule.get("article"):
                raise ValueError("unsupported binding")
            selected = rule["edition"]
            dates = [cfg["before"], cfg["after"]] if selected == "latest" else [selected] * 2
            sides = []
            if not literal.endswith(cfg["suffix"]):
                raise ValueError("unexpected suffix")
            for day in dates:
                table = data[day]
                result = table[rule["row"]]
                if "rank" in rule:
                    spec = rule["rank"]
                    if len(table) != spec["size"] or set(table) != set(data[dates[0]]):
                        raise ValueError("cohort changed")
                    values = sorted(table.values(), reverse=True)
                    if spec["method"] != "competition" or values.count(result) != spec["tied"]:
                        raise ValueError("review ties")
                    result = values.index(result) + 1
                sides.append(number(str(result)))
            action = (
                "review"
                if number(literal) != sides[1]
                else ("matches_update" if sides[0] != sides[1] else "keep")
            )
            results[name] = {"action": action, "line": line_no, "evidence": sides}
    if results.keys() != cfg["claims"].keys():
        raise ValueError("incomplete")
    return results
