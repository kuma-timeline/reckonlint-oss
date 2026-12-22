"""Regenerate the fictional exports with docling-core==2.110.0 (optional)."""

import json
from pathlib import Path

from docling_core.types.doc import (
    BoundingBox,
    DocItemLabel,
    DoclingDocument,
    ProvenanceItem,
    Size,
    TableCell,
    TableData,
)

folder = Path(__file__).resolve().parent
headers = ["会社", "台数"]


def location(page, y, n):
    return ProvenanceItem(page_no=page, bbox=BoundingBox(l=60, t=y, r=455, b=y - 26), charspan=(0, n))


def generate(note, path):
    d = DoclingDocument(name="Local sample")
    for page in [1, 2]:
        d.add_page(page_no=page, size=Size(width=612, height=792))
    for page, (name, value, text) in enumerate(
        [("甲", "500", note), ("乙", "230", "确认为已交付")], 1
    ):
        foot = d.add_text(label=DocItemLabel.FOOTNOTE, text=text, prov=location(page, 62, len(text)))
        cells = []
        for i, row in enumerate([headers, [name, value]]):
            for j, data in enumerate(row):
                cells.append(
                    TableCell(
                        text=data,
                        column_header=i == 0,
                        start_col_offset_idx=j,
                        end_col_offset_idx=j + 1,
                        start_row_offset_idx=i,
                        end_row_offset_idx=i + 1,
                    )
                )
        table = d.add_table(
            data=TableData(num_rows=2, num_cols=2, table_cells=cells), prov=location(page, 677, 0)
        )
        table.footnotes.append(foot.get_ref())
    path.write_text(
        json.dumps(d.export_to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    reloaded = DoclingDocument.load_from_json(path)
    assert (
        len(reloaded.tables) == 2
        and str(reloaded.tables[1].footnotes[0].resolve(reloaded).text) == "确认为已交付"
    )
    print(path.name, reloaded.version)


if __name__ == "__main__":
    generate("すでに納車した分のみ", folder / "old.json")
    generate("受注済みの未納車分も含む", folder / "new.json")
