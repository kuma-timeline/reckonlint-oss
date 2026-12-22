"""Read a declared subset of DoclingDocument JSON without running a converter.

The caller explicitly binds stable keys, table sections and notes. Header drift,
unresolved references and spanned/ragged cells stop the capture for remapping.
"""

from __future__ import annotations

import re

from .contract import dump, exact, label, require, strings


def reference(x, kind):
    return isinstance(x, str) and re.fullmatch(r"#/" + kind + r"/(?:0|[1-9][0-9]*)", x) is not None


def validate_mapping(s):
    data = s.get("mapping")
    if s["format"] == "docling-text":
        exact(data, ["texts"])
        names = data["texts"]
        require(
            isinstance(names, dict)
            and names
            and all(label(k) and reference(r, "texts") for k, r in names.items())
            and strings(list(names.values())),
            "bind each stable text id to one local text reference",
        )
        require(
            not s.get("columns") and s.get("key", ["id"]) == ["id"],
            "text keys are specified in the mapping",
        )
        return
    exact(data, ["headers", "tables"])
    headers = data["headers"]
    require(strings(headers) and headers, "supply exact, unique column headers")
    labels = {s.get("columns", {}).get(h, h) for h in headers}
    require(
        len(labels) == len(headers)
        and "footnote" not in headers
        and "footnote" not in labels
        and "footnote" not in s.get("columns", {})
        and set(s.get("key", ["id"])) <= labels,
        "table needs distinct columns, a stable key and a free footnote field",
    )
    require(isinstance(data["tables"], list) and data["tables"], "choose at least one table")
    chosen = set()
    for spec in data["tables"]:
        exact(spec, ["ref", "notes"], ["context"])
        ref = spec["ref"]
        require(
            reference(ref, "tables") and ref not in chosen, "expected a unique local table reference"
        )
        chosen.add(ref)
        extra = spec.get("context", [])
        require(
            strings(spec["notes"])
            and strings(extra)
            and not set(spec["notes"]) & set(extra)
            and all(reference(x, "texts") for x in spec["notes"] + extra),
            "bind exact note references",
        )


def resolve(doc, ref, kind):
    require(reference(ref, kind), "only local Docling references are supported")
    seq = doc.get(kind)
    i = int(ref.split("/")[-1])
    require(isinstance(seq, list) and i < len(seq), "unresolved Docling reference")
    item = seq[i]
    require(isinstance(item, dict) and item.get("self_ref") == ref, "mismatched self reference")
    prov = item.get("prov")
    require(
        isinstance(prov, list)
        and prov
        and all(
            isinstance(p, dict) and type(p.get("page_no")) is int and p["page_no"] >= 1 for p in prov
        ),
        "page provenance required",
    )
    location = [
        {"ref": ref, "page": p["page_no"], "bbox": p.get("bbox"), "charspan": p.get("charspan")}
        for p in prov
    ]
    return item, location


def paragraph(doc, ref):
    item, loc = resolve(doc, ref, "texts")
    require(label(item.get("text")), "missing paragraph or note")
    return item["text"], loc


def linked(item, key):
    seq = item.get(key, [])
    require(
        isinstance(seq, list)
        and all(isinstance(x, dict) and reference(x.get("$ref"), "texts") for x in seq),
        "broken text link",
    )
    return [x["$ref"] for x in seq]


def grid(data, headers):
    require(isinstance(data, dict), "missing table data")
    m, n = data.get("num_rows"), data.get("num_cols")
    cells = data.get("table_cells")
    require(
        type(m) is int
        and type(n) is int
        and m >= 1
        and n == len(headers)
        and isinstance(cells, list)
        and m * n == len(cells),
        "table size or coverage mismatch",
    )
    index = {}
    for k, cell in enumerate(cells):
        require(isinstance(cell, dict), "malformed cell")
        i = cell.get("start_row_offset_idx")
        j = cell.get("start_col_offset_idx")
        require(
            type(i) is int
            and type(j) is int
            and 0 <= i < m
            and 0 <= j < n
            and (i, j) not in index
            and cell.get("end_row_offset_idx") == i + 1
            and cell.get("end_col_offset_idx") == j + 1
            and cell.get("row_span", 1) == 1
            and cell.get("col_span", 1) == 1
            and not cell.get("row_section")
            and "ref" not in cell
            and isinstance(cell.get("text"), str),
            "ambiguous, merged or missing cell",
        )
        require(
            cell.get("column_header", False) is (i == 0), "expected exactly one flagged header row"
        )
        index[i, j] = (cell["text"], k, cell.get("bbox"))
    require(
        [index[0, j][0] for j in range(n)] == headers, "Docling header changed, recheck the mapping"
    )
    for i in range(1, m):
        row = {h: index[i, j][0] for j, h in enumerate(headers)}
        yield (
            row,
            {
                "row": i,
                "cells": {
                    h: {"index": index[i, j][1], "bbox": index[i, j][2]}
                    for j, h in enumerate(headers)
                },
            },
        )


def extract(doc, s):
    require(
        isinstance(doc, dict)
        and doc.get("schema_name") == "DoclingDocument"
        and isinstance(doc.get("version"), str)
        and re.fullmatch(r"1\.[0-9]+\.[0-9]+", doc["version"]),
        "expected DoclingDocument 1.x JSON",
    )
    mapping = s["mapping"]
    if s["format"] == "docling-text":
        for key, ref in mapping["texts"].items():
            text, loc = paragraph(doc, ref)
            yield {"id": key, "value": text}, dump(loc)
        return
    for spec in mapping["tables"]:
        table, loc = resolve(doc, spec["ref"], "tables")
        notes = linked(table, "footnotes")
        require(notes == spec["notes"], "table footnote references changed, recheck the mapping")
        conditions = {}
        for kind, refs in [
            ("notes", notes),
            ("context", spec.get("context", [])),
            ("captions", linked(table, "captions")),
        ]:
            values = []
            for ref in refs:
                text, pages = paragraph(doc, ref)
                values.append(text)
                loc.extend(pages)
            conditions[kind] = values
        for cells, pos in grid(table.get("data"), mapping["headers"]):
            # Store the note text in the row signature. Page/box movements
            # change the locator only, not the meaning of the cited value.
            yield {**cells, "footnote": dump(conditions)}, dump({"items": loc, **pos})
