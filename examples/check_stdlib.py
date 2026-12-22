"""Check whether static absolute import roots appear in two interpreter catalogs.

A separate file supplied with --file is parsed without executing it. Use only
trusted local catalogs and small source files. A catalog entry does not mean
the module can be imported on this machine. No catalogs are distributed.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import reckonlint as rl  # noqa: E402


def fingerprint(names):
    return sha256(json.dumps(names, separators=(",", ":")).encode()).hexdigest()


def catalog():
    names = sorted(sys.stdlib_module_names)
    return dict(
        python=f"{sys.implementation.name}-{sys.version.split()[0]}",
        captured=datetime.now(timezone.utc).isoformat(),
        names=names,
        sha256=fingerprint(names),
    )


def source(snapshot):
    names = snapshot["names"]
    if not (
        isinstance(names, list)
        and names
        and all(isinstance(n, str) and n.isidentifier() for n in names)
        and sorted(set(names)) == names
        and fingerprint(names) == snapshot["sha256"]
    ):
        raise ValueError("inconsistent catalog")
    return dict(
        state="available",
        version=snapshot["python"],
        captured_at=snapshot["captured"],
        revision=snapshot["sha256"],
        schema_id="module-name/1",
        extractor={"id": "stdlib-names", "version": "1"},
        origin="sys.stdlib_module_names",
        url="https://docs.python.org/3/library/sys.html",
        rights={"reuse": "local", "basis": "Locally observed interpreter metadata for maintenance"},
        completeness="complete",
        evidence="All names from sys.stdlib_module_names, sorted",
        scope=dict(
            unit="module names",
            period="runtime edition",
            region="all platforms",
            population="names reported by the interpreter",
            definition="top-level standard library names",
            footnote="Includes modules disabled in this build or unavailable on this platform",
            exception="No conclusion about submodules or runtime imports",
            exclusion="Test modules and submodules are not enumerated",
            grouping="exact name",
        ),
        rows=[{"id": n} for n in names],
    )


def bindings(files):
    uses = defaultdict(set)
    for path in files:
        if path.is_symlink() or not path.is_file():
            raise ValueError("choose a regular source file")
        label = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name
        for node in ast.walk(ast.parse(path.read_bytes())):
            if isinstance(node, ast.Import):
                roots = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                roots = [node.module.split(".")[0]]
            else:
                continue
            for name in roots:
                if not name.isascii():
                    raise ValueError("this example requires ASCII import roots")
                uses[name].add(f"{label}#L{node.lineno}")
    if not uses:
        raise ValueError("no static absolute import roots")
    return [
        dict(
            id="stdlib-" + name,
            op="count",
            select={"source": "stdlib", "ids": [name]},
            expected="1",
            outputs=sorted(lines),
        )
        for name, lines in sorted(uses.items())
    ]


def inspect(files, before, after):
    plan = dict(
        schema="reckonlint/1",
        project="interpreter-catalog",
        before={"stdlib": source(before)},
        after={"stdlib": source(after)},
        claims=bindings(files),
    )
    with TemporaryDirectory() as work:
        summary = rl.run(plan, work)
        return dict(
            catalogs=[
                dict(python=item["python"], names=len(item["names"]), sha256=item["sha256"])
                for item in (before, after)
            ],
            checked=summary["checked"],
            review=summary["review"],
            unknown=summary["unknown"],
            changed_names=summary["changed_keys"],
            reused=summary["after_reused"],
            affected=list(rl.impact(work, summary["job"])),
        )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    choice = ap.add_mutually_exclusive_group()
    choice.add_argument("--save", type=Path, help="save a new local snapshot and stop")
    choice.add_argument("--before", type=Path, help="compare with a trusted earlier snapshot")
    ap.add_argument("--file", type=Path, help="one source file in place of the shipped runtime")
    args = ap.parse_args()
    try:
        now = catalog()
        if args.save:
            if args.file:
                ap.error("--file is only for checks")
            with args.save.open("x", encoding="utf-8") as out:
                json.dump(now, out, sort_keys=True)
            print(
                json.dumps(dict(python=now["python"], names=len(now["names"]), sha256=now["sha256"]))
            )
            return 0
        before = json.loads(args.before.read_bytes()) if args.before else now
        files = [args.file] if args.file else sorted((ROOT / "reckonlint").rglob("*.py"))
        result = inspect(files, before, now)
    except (OSError, TypeError, ValueError, SyntaxError, KeyError, rl.Problem) as e:
        print(json.dumps({"error": type(e).__name__}), file=sys.stderr)
        return 3
    print(json.dumps(result, sort_keys=True))
    return 2 if result["unknown"] else int(bool(result["review"]))


if __name__ == "__main__":
    sys.exit(main())
