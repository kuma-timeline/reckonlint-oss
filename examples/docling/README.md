# Mapped DoclingDocument inputs

The two synthetic exports were written and reloaded by Docling Core 2.110.0 (schema 1.13.0). Running the checks needs only ReckonLint.

```sh
python3 -m reckonlint check examples/docling/plan.json --work .reckonlint-tables --html tables.html
```

The Japanese note on page 1 changes from deliveries only to including outstanding orders. The amount 500 and total 730 survive. Both need review. The Chinese note associated with the second table stays the same. Its 230 remains unaffected. A fourth assertion compares the first note literally. Exit code 1 is expected.

`docling-table` uses an ordered list of explicit table references. It checks each repeated header against `mapping.headers`, follows linked captions and validates each table’s `notes` against its `footnotes` references. Optional `context` accepts reviewed additional text references for such cases as unlinked definitions. Select one stable row key across all included tables. The separate `docling-text` mapping binds stable IDs to local text references. No remote object or image is loaded.

Use one flagged header row, rectangular unmerged cells and page provenance. Unsupported layouts, changed header labels, broken links and ambiguous cells stop the import for review. Page numbers, source item references, cell indices, character spans and available bounding boxes are included in the trace. The reader only validates the used subset of 1.x JSON. A cell can lack a bounding box. The tool cannot infer the true page of an ambiguous cell, or detect an omission in the original converter.

To regenerate in a separate environment with `docling-core==2.110.0` run `python3 examples/docling/build.py`. The script rewrites the two example files. The public [table layout discussion](https://github.com/docling-project/docling/issues/2976), [footnote example](https://github.com/docling-project/docling/issues/433) and [header associations proposal](https://github.com/docling-project/docling-core/issues/996) explain why mapping choices matter. These fixtures exercise a downstream contract. They do not establish that the cited extraction issues were fixed or reproduced.
