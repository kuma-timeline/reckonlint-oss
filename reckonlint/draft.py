"""Generate reviewable TOML from deliberately placed markers. No data discovery."""

from __future__ import annotations

import json
import os
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from .brief import _date, _read_article
from .contract import META, identifier, label, local_file, require
from .storage import default_unit, filehash


def quote(s):
    require(label(s) and all(ch.isprintable() for ch in s), "use printable labels")
    return json.dumps(s, ensure_ascii=False)


def draft(
    csv,
    day,
    *,
    article=None,
    project="article",
    percent=False,
    id_column="id",
    value_column="value",
    root=".",
    unit_bytes=None,
):
    """Return a whole draft with --article, otherwise just a new edition stanza."""
    root = Path(root)
    _date(day)
    csv = Path(csv).as_posix()
    path = local_file(root, csv)
    sha = filehash(path)
    captured = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    lines = []
    if article is not None:
        require(identifier(project), "invalid project ID")
        require(id_column != value_column, "choose distinct CSV columns")
        file = Path(article).as_posix()
        require("#" not in file, "invalid article name")
        doc = local_file(root, file)
        require(doc != path, "choose distinct article and CSV files")
        suffix = "%" if percent else ""
        limit = default_unit() if unit_bytes is None else unit_bytes
        require(type(limit) is int and limit > 0, "give a positive --unit-bytes")
        marks, _ = _read_article(doc, file, suffix, limit)
        require(marks, "mark at least one numeric literal in the article")
        lines = [
            "# Review every row key and time binding. Read the data terms first.",
            'schema = "reckonlint-brief/1"',
            f"project = {quote(project)}",
            f"article = {quote(file)}",
            f'suffix = "{suffix}"',
            'origin = "Local CSV export"',
            'extractor = { id = "csv", version = "1" }',
            f'before = "{day}"',
            f'after = "{day}"',
        ]
        if (id_column, value_column) != ("id", "value"):
            lines += [f'columns = {{ {quote(id_column)} = "id", {quote(value_column)} = "value" }}']
        lines.extend(
            [
                "",
                "[claims]",
                "# Each ID initially selects the same CSV key. Change the right side if needed.",
            ]
        )
        for key in marks:
            lines.append(f'{quote(key)} = {{ row = {quote(key)}, edition = "latest" }}')
        lines.extend(
            [
                "",
                "[rights]",
                'reuse = "unknown"',
                'basis = "An operator must verify permission before use."',
                "",
                "[scope]",
                "# Uncomment and describe each field that you have verified.",
            ]
        )
        lines.extend(f'# {key} = ""' for key in META)
        lines.append("")
    else:
        require(
            not percent and project == "article" and (id_column, value_column) == ("id", "value"),
            "use --article to generate project, suffix or column settings",
        )
    lines.extend(
        [
            f"[editions.{day}]",
            f"path = {quote(csv)}",
            f'sha256 = "{sha}"',
            f'revision = "local-sha256-{sha}"',
            f'captured_at = "{captured}"',
            "# Upgrade to complete only after checking the declared population.",
            'completeness = "unknown"',
            '# evidence = ""',
            "",
        ]
    )
    result = "\n".join(lines)
    tomllib.loads(result)
    return result


def write_new(output, content):
    path = Path(output)
    require(
        path.parent == Path(".") and path.suffix == ".toml", "write a new TOML file in this directory"
    )
    require(not path.exists() and not path.is_symlink(), "choose a new draft filename")
    with open(
        path, "x", encoding="utf-8", newline="\n", opener=lambda p, f: os.open(p, f, 0o600)
    ) as w:
        w.write(content)
