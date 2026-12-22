# What a check means

A `reckonlint/1` plan declares two observations of each source, a stable project ID and a nonempty list of assertions. Start with [the small complete plan](../reckonlint/demo.json). All declarations are local, trusted input. Source contents can be untrusted.

### Editor assistance

Use the [Draft 2020-12 schema](../reckonlint/plan.schema.json) locally or print it with `reckonlint schema`. Associate it in the editor settings. Avoid adding an extra `$schema` property to the strict plan. The schema covers common shapes, required fields and operation options. It cannot check that IDs resolve across both editions, an expression is canonical, an extraction is faithful or a population is complete. Run `validate`, then `check`, then inspect the result. An editor may send documents to a remote service depending on its settings.

## Source identity and coverage

`before` and `after` are objects with the same source IDs. Use ASCII letters or digits first, then letters, digits, `_`, `-` or `.` in project, claim and source IDs. Keep IDs stable within a workspace. New editions require new version labels. One project owns one workspace.

| Source field | Contract |
|---|---|
| `version` | Nonempty immutable edition label within a source. A new extraction, changed rights or corrected coverage deserves a new version. |
| `captured_at` | ISO timestamp with timezone. Optional `published_at` records a date or timestamp. The two roles are different. |
| `origin`, `url`, `revision` | Optional upstream identity, public HTTPS reference without credentials, query or fragment, and exact edition reference. Keep the URL stable across releases. The program never fetches these strings. Use `revision` for a versioned URL or upstream checksum. |
| `state` | `available` or `partial` with data. Use `unavailable`, `withdrawn` or `superseded` without a data object. Optional `reason` documents the observation. Use a fresh observation version for an outage. |
| `schema_id`, `extractor` | Declare the shape and an object with `id` and `version` for the converter. Track changes in the converter or its interpretation. |
| `scope` | All nine nonempty strings are needed for a conclusive check. Declare `unit`, `period`, `region`, `population`, `definition`, `footnote`, `exception`, `exclusion`, `grouping`. Write an explicit “none” only after checking. Omitting a field makes coverage uncertain. |
| `completeness`, `evidence` | `complete`, `partial` or `unknown`. A conclusion requires `complete` and a nonempty explanation, such as a reconciled count and publication reference. A filename or a row count alone cannot establish this. |
| `rights` | State `reuse` as `local`, `unknown` or `permitted` plus a nonempty `basis`. For `permitted` include `attribution`. The operator establishes permission for the intended use. Permission to read, retain, redistribute and send to a model can differ. |
| Input | Supply one of `rows`, `path` or `pinned: true` with `sha256` for readable inputs. `path` is relative to the plan folder. Traversal and symlinks are refused. `pinned` refers to an existing content object in this workspace. |
| `sha256` | Optional expected digest of the raw input bytes, 64 lowercase hexadecimal digits. Files are hashed on capture. Inline data is serialized as canonical input in the selected format. A digest identifies bytes only. |

Use explicit source revisions for corrections. The operator orders comparisons. Version strings and metadata dates do not determine which observation is current. Review freshness before staging a plan, particularly for older inputs submitted with a new capture date or a different execution mode. A `before` observation can still be historically informative after the source becomes inaccessible. A withdrawal permanently fences that source ID in this workspace. Do not change IDs to bypass a withdrawal. Reassess authority and retention outside the tool before any new use.

## Records and source positions

| `format` | Accepted representation |
|---|---|
| `jsonl` (default) | One object per UTF-8 line. Blank lines are invalid. Inline `rows` use compact JSONL sorted by object key with a final LF. |
| `csv` | UTF-8, optional BOM, comma delimiter, unique header, standard double quotes. Multi-line fields retain the physical ending line. |
| `json` | A local array of records. Array offsets start at zero. |
| `json-map` | An object at an RFC 6901 `pointer` through object fields. Map keys become `id`, scalar values become `value`. Escape `~` as `~0` and `/` as `~1`. |
| `bundles` | JSONL objects containing a nonempty `doc` string and a nonempty `blocks` array. Each block inherits `doc`. Block keys must be stable across the selected source. |
| `patch` | After-side JSONL or inline changes bound to `base_sha256`. See below. |
| `docling-text` and `docling-table` | Explicitly mapped local Docling JSON. [Supported subset and guardrails](../examples/docling/README.md). |

Rows contain flat strings, integer cells or null. Preserve identifiers as strings, including leading zeroes. Use decimal strings for measurements to preserve the intended value. JSON fractional literals are read as lexical strings. Duplicated JSON fields, duplicate CSV headings, ragged records and ambiguous column mappings fail intake.

`columns` optionally renames incoming fields to canonical names before key construction. `key` defaults to `["id"]`. A composite key becomes a compact JSON array string, e.g. `["A","2025"]`, with exact code points. Use that whole string in `ids` or `target`. Keys must be nonempty strings in the original row. Do not use a mutable measurement as the key. `loc` adds a source locator to the physical input location. `index` lists dimensions to accelerate equality tests, such as `["market","year"]`.

The meaning of a numeric row comes from `value`, the declared scope, matching dimensions and any fields bearing the names of the nine scope attributes. A numeric unit conflicting with the declared unit is unresolved. Other columns can be used in explicit filters. Extra fields alone do not automatically become conditions. Bind a separately versioned paragraph or table via `requires` when its meaning matters.

## Rules

A rule has `id`, `op` and `select`. Optional `title`, `title_ja` and `outputs` identify the human claim and affected artifacts. The tool never follows the output labels.

1. **Row or paragraph.** A selector can specify `ids`. `value` and `text` require one matching record. Text comparisons preserve case and Unicode. Empty text is unknown.
2. **Scope and conditions.** `requires` adds selectors for linked supporting clauses. Their complete selected rows, including text, enter the condition signature. A missing required key or empty required selection is unresolved.
3. **Membership.** `select` binds a source and optional exact-string `where` dimensions, combined with AND. `ids` further intersects that set. A row with a missing filter field is ambiguous unless another field already excludes it. Both old and new predicates matter, even if the old result was empty.
4. **Calculation.** Arithmetic uses rational numbers. The consumer chooses compatible units and periods for cross-source formulae. There is no spontaneous conversion, grouping, denominator selection or inference of which observations to omit.

| Operation | Value and required parameters |
|---|---|
| `value`, `text` | One numeric cell or one literal string. |
| `count`, `absent` | Count of members or a Boolean testing emptiness. A certified empty population can produce `"0"` and `true`. A missing amount does not erase a present row. |
| `sum`, `mean`, `min`, `max` | Exact calculation over selected amounts. An empty input is unresolved. |
| `rank` | Descending, with `target` key. `ties` is `competition` (1, 1, 3) or `dense` (1, 1, 2). Result includes position and number sharing it, including the target. Optional positive integer `expected_size` holds a calculation when the selected row count differs. It cannot verify identity or completeness by itself. |
| `ratio` | Sum of main selection divided by sum of `denominator` selector. An empty input or zero denominator is unresolved. |
| `threshold` | Test sum, or ratio when `denominator` is provided. Supply `limit` as a decimal string and `cmp` from `<`, `<=`, `>`, `>=`, `==` or `!=`. For ten percent use `"0.1"`. |

`expected` is an optional check against the published assertion. Use canonical rational strings such as `"25"` or `"1/10"`, a Boolean, a literal string for text, or `{"rank":1,"ties":1}`. Both sides are checked. A mismatch on an otherwise stable claim still needs review. Decimal inputs exceeding 1,024 characters or with an absolute exponent above 1,024 are unresolved to bound arithmetic expansion.

Use `previous` to specify a different complete earlier formula with the same operation and ordered source roles. For example, a cutoff of 8 can become 9 without changing a Boolean answer.

```json
{
  "id":"limit", "op":"threshold", "select":{"source":"s"}, "cmp":">=", "limit":"9",
  "previous":{"op":"threshold","select":{"source":"s"},"cmp":">=","limit":"8"}
}
```

### Sparse changes

First obtain the raw before digest from `inputs["before/s"].sha256` in the report. An update declares `format: "patch"` and `base_sha256` in its after spec. Provide whole replacement rows for inserted or edited keys. A deletion contains only key fields and `"_delete": true`. Patch keys must be unique and deletions must exist. Use the same key, columns, dimension indexes, schema and extractor as the available base. A patch targets a flat source or bundled records, never a Docling or JSON map projection.

```jsonl
{"id":"J","year":"2025","value":"12100"}
{"id":"C","_delete":true}
```

For bundled records carry `doc` in the replacement. Every omitted key is inherited from the pinned base. The update must be exhaustive for that edition. Without a reliable upstream change feed use full snapshots. A patch plus its base is one comparison. Supply a materialized new snapshot as the next baseline. There is no implicit patch chain.

## Outcomes and conservative handling

| Primary state in priority order | Meaning |
|---|---|
| `review_required` for withdrawal or supersession | Stop current reuse and inspect the historical context. |
| `source_unavailable` | A retrieval or access failure rules out a conclusion about deletion. |
| `incomplete_or_unknown` | Missing coverage, ambiguous keys, missing target, invalid measurement, zero denominator or incomplete condition. |
| `scope_or_definition_changed` | Source semantics, a declared condition or the formula changed. |
| `result_changed` | The value or Boolean answer changed under the declared rules. |
| `set_membership_changed` | Different membership with the same result. |
| `review_required` for a surviving expectation mismatch | The rule and published expectation disagree. |
| `unchanged` | Comparable result and membership still agree. Values of individual inputs may have changed. |

Read all `reasons`. Several signals can coexist. No primary state constitutes publication permission. A structural intake error stops the job rather than producing a clean report. Inspect `status`, repair the input with an appropriate new version and submit a fresh plan. The [operations guide](operations.md) explains delivery holds and recovery.
