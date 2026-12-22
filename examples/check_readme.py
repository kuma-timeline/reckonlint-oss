"""Keep the numbers in this project's own article in sync with its cited files.

The parser is intentionally limited to the explicit README format. If the
template changes, fail closed. Do not infer scope from prose or run Markdown.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import reckonlint as rl  # noqa: E402

DATA = ROOT / "examples/cldr"
ARTICLE = ROOT / "README.md"
EDITIONS = ("45", "47")
CODES = ("RE", "BT", "GY")
AMOUNT = r"([1-9][0-9]{0,2}(?:,[0-9]{3})*)"
ROW = re.compile(r"\| ([A-Z]{2}) \([^|]+\) \| " + AMOUNT + r" \| " + AMOUNT + r" \| [^|]+ \|")
PARAGRAPH = re.compile(
    r"[^*]*Unicode CLDR 45 and 47[^*]*\*\*Réunion \(RE\) stayed at "
    + AMOUNT
    + r"\*\*\. Its position among the \*\*([1-9][0-9]*) literal entries\*\* "
    r"went from \*\*([1-9][0-9]*) to ([1-9][0-9]*)\*\*\..*"
)
TITLE = "| Code | Edition 45 | Edition 47 | Consequence for RE |"


def plan_for(article: str):
    template = json.loads((DATA / "population.json").read_bytes())
    sources = {
        "release" + number: template[side]["territories"]
        for number, side in zip(EDITIONS, ("before", "after"), strict=True)
    }
    if any(sources["release" + n]["version"] != n + ".0.0" for n in EDITIONS):
        raise ValueError("unexpected upstream edition")
    lines = article.splitlines()
    hits = [(i, m) for i, s in enumerate(lines, 1) if (m := PARAGRAPH.fullmatch(s))]
    if len(hits) != 1 or lines.count(TITLE) != 1:
        raise ValueError("review the article bindings")
    line, passage = hits[0]
    start = lines.index(TITLE) + 2
    if len(lines) <= start + len(CODES) or lines[start + len(CODES)].strip():
        raise ValueError("unexpected table extent")
    entries = {}
    for i in range(start, start + len(CODES)):
        found = ROW.fullmatch(lines[i])
        if not found or found[1] not in CODES or found[1] in entries:
            raise ValueError("ambiguous table")
        entries[found[1]] = i + 1, found

    claims = []
    for column, edition in enumerate(EDITIONS, 2):
        source = "release" + edition

        def add(label, op, expected, line_number, *, code=None, source=source, **extra):
            select = {"source": source}
            if code:
                select["ids"] = [code]
            claims.append(
                dict(
                    id=f"{source}-{label}",
                    op=op,
                    expected=expected,
                    select=select,
                    outputs=[f"README.md#L{line_number}"],
                    **extra,
                )
            )

        for code, (row_line, fields) in entries.items():
            add("table-" + code, "value", fields[column].replace(",", ""), row_line, code=code)
        add("excerpt", "value", passage[1].replace(",", ""), line, code="RE")
        add("size", "count", passage[2], line)
        # The example uses competition ranking and assumes a unique target.
        add(
            "position",
            "rank",
            {"rank": int(passage[column + 1]), "ties": 1},
            line,
            target="RE",
            ties="competition",
        )
    # Each side deliberately refers to the same pinned files. A transcription
    # error alone must trigger review, including when no source digest moves.
    return dict(schema="reckonlint/1", project="readme", before=sources, after=sources, claims=claims)


def inspect_article(article):
    with TemporaryDirectory() as w:
        result = rl.run(plan_for(article), w, root=DATA)
        return dict(
            checked=result["checked"],
            review=result["review"],
            unknown=result["unknown"],
            changed_keys=result["changed_keys"],
            affected=list(rl.impact(w, result["job"])),
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--article", type=Path, default=ARTICLE, help="a copy of this README to check")
    a = p.parse_args()
    try:
        result = inspect_article(a.article.read_text(encoding="utf-8"))
    except (OSError, ValueError, rl.Paused):
        print('{"error":"check article template, files and resources locally"}', file=sys.stderr)
        return 3
    print(json.dumps(result, sort_keys=True))
    return 2 if result["unknown"] else int(bool(result["review"]))


if __name__ == "__main__":
    raise SystemExit(main())
