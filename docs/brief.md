# Bind a real article to CSV editions

Start with one sentence and one known control. The [bundled case](../reckonlint/starter/) has a complete configuration. These steps use the [installed CLI](../README.md#install-a-local-wheel) in a separate folder with authorized local inputs. If you just want to see the result, [try the source ZIP](../README.md#try-two-updates-with-one-command) first. Keep the article, configuration and CSVs outside the source checkout. Exclude `.reckonlint*`, ledgers, plans and HTML from commits unless you intentionally reviewed the exact public files.

## First check with your own data

Use this **invented** practice example, or supply your own files. Save `january.csv` as UTF-8.

```csv
id,value
north,12.5
south,8.2
```

In `brief.md` put the complete displayed numeric literal including its sign and percent symbol inside the two comments.

```md
Growth was <!--rl:north-->12.5%<!--/rl--> in the north and <!--rl:south-->8.2%<!--/rl--> in the south.
```

```sh
reckonlint draft january.csv --article brief.md --date 2026-01-31 --percent --out reckonlint.toml
reckonlint brief --text
```

**Expect exit 2 (hold) on this first run.** A draft starts with unknown permission and coverage. It cannot certify either. It computes the local CSV digest, records the capture time, finds marker names and proposes same-name keys. It does not verify that the selected rows are the right ones. For another export, add `--id-column key --value-column score`. Leave off `--percent` for plain decimals. Use one unit and suffix per brief.

For this invented example only, update the generated settings as follows. Keep the generated paths, dates and digests. Replace tables of the same name rather than duplicating them.

```toml
[rights]
reuse = "local"
basis = "Invented local exercise"

[scope]
unit = "percent"
period = "January 2026 compared with December 2025"
region = "Invented north and south"
population = "Both regions in this exercise"
definition = "Monthly volume growth"
footnote = "Shown to one decimal place"
exception = "None in the example"
exclusion = "Exclude annual comparisons"
grouping = "One estimate per region"
```

In `[editions.2026-01-31]` set `completeness = "complete"` and uncomment the evidence line, giving `evidence = "Reconciled both named regions to the two exercise rows."`. Run `reckonlint brief --text` again. Expect 0. With your own sources, document real permission, a coverage basis, edition link or archive ID in `revision`, `origin` and the extractor identity. Declare `reuse = "permitted"` only with proper attribution and a verified permission for the intended use. Local checks never authorize redistribution or model input.

## Next release

This is the local workflow. For pull requests, [approve the next edition separately](../examples/ci/README.md#next-month) on the trusted base before updating the article.

Save `february.csv` with the same two headers and the same period of observation. Change only `north` to `12.1`. This February publication corrects the January observation.

```sh
reckonlint draft february.csv --date 2026-02-28
```

This prints just the new edition table. Append that table to your configuration. Check its scope, record a new coverage basis and set its completeness accordingly. At the **top** of the file, keep `before = "2026-01-31"` and change `after` to `"2026-02-28"`. Leave the old table and old CSV intact.

```sh
reckonlint brief --text --html pending.html
```

Exit 1 identifies the first number. Fix just the north value to `12.1%` in the article. The next run returns 0 with one `matches_update`. Turn on `--strict` to keep all source changes visible as review requests. A scope change, broken linkage, withdrawal or missing row cannot use this narrow exception.

## Current or historical

- `edition = "latest"` compares the two named editions in order. It never fetches a newer one. `after` must be the newest listed date. Same-day comparison is supported for an initial self-check. Multiple distinct editions published the same day require a [full plan](contract.md).
- `edition = "2026-01-31"` binds both sides to that **exact** listed release. A reviewed CSV SHA-256 is required even in a fresh workspace. This protects the selected bytes. A reviewer must protect the declaration and date. Keep pinned releases listed on later updates.
- An identifier such as `north` is the marker, not necessarily the row key. Edit `row` to map it. A second mention uses its own marker. A binding can set `article` to another relative file, `title` and `title_ja` to readable labels and `requires = ["note-id"]` to attach a separate text row from the same edition.
- Add `scope = { footnote = "Revised measurement procedure" }` **inside the new edition table** to override a common field. A general scope change affects the series. Use row-specific `requires` for a local footnote.
- Unreadable editions can use `state = "unavailable"` with `completeness = "unknown"`, timestamp, revision and optional reason. Remove `path` and `sha256` from that edition. An outage provides no evidence of deletion. A declared `withdrawn` edition fences the whole series, including fixed quotes, in this ledger. Follow the source's retention rules. Fencing is not erasure. Do not bypass a withdrawal by starting another ledger.
- Draft and certified metadata have different identities. A changed certified edition cannot reuse the same date in a ledger. Document legitimate corrections as new releases or use explicit versions in full plans.

## Boundaries and automation

Each marker uses a distinct ASCII identifier starting with a letter or digit, then letters, digits, periods, underscores or hyphens. TOML keys containing periods need quotes. Each pair must be on one UTF-8 line, surrounding one ungrouped decimal with optional ASCII sign and the declared suffix. `12.5%` means `12.5` in a percent-valued file. When using a percent suffix, give each selected edition the unit `percent` (or `%` or `percentage`). A conflicting unit, including percentage points, is an error. No conversion or rounding is inferred. Use a typed projection for dates, currency rounding or ranges. Source rows use `id,value` plus optional [flat columns](contract.md).

Use ordinary prose. Both local checks and the PR gate reject common ambiguous contexts such as fenced or inline code, comments, raw HTML on the marker line, adjacent character references and invisible controls. This is a conservative source-level check. It does not interpret Markdown, negation, signs written in words or generated pages. Check that your renderer preserves the intended visible text. Protect the registry separately. Removing both a marker and its registration, choosing the wrong date or neglecting a dependency can remove a check entirely. A body digest in the JSON identifies what was read. The ledger preserves typed rules, locations and evidence, not an archive of the entire article. Keep your authored versions in version control.

`brief` emits `reckonlint-brief-report/1` JSON. Inspect `exit`, `current` and `phase` before using `items`. A paused, withdrawn, historical or blocked job may have no items. `review` and `hold` are disjoint. `changes` counts raw core review flags, including expectation mismatches. `matches_update` means the number matches the new value, regardless of who edited it. An item retains the engine state, signals, edition pair, literal, file and line. `--counts` strips content from normal CI output. `--text` is for private local inspection.

| Exit | Meaning | Next step |
|---:|---|---|
| 0 | Every registered number agrees under the selected policy | Check coverage and context manually |
| 1 | Review | Open a fresh HTML report or inspect the reported lines |
| 2 | Hold, incomplete job or historical replay | Resolve evidence or permission, or resume the current observation |
| 3 | Bad contract, mismatched bytes or runtime failure | Inspect the local error and fix the cause |

The default ledger is `.reckonlint-brief` beside the TOML. Use `--work PATH` for a separate private directory. Rerun the same command after a controlled pause, lifting `--batches` or `--seconds`. For an interrupted capture inspect `jobs`, `status` and [recovery guidance](operations.md). Do not use an older successful check to authorize a failed update. `report`, `trace`, `impact`, `verify JOB --rebuild` and `resume` operate on the underlying comparison. They preserve raw flags even after an edit. Rerun `brief` on the actual article for the editorial decision.

```python
import reckonlint as rl

result = rl.brief("reckonlint.toml", "private-ledger")
if result["current"] and "items" in result:
    for key, item in result["items"].items():
        if item["action"] in {"review", "hold"}:
            print(key, item["file"], item["line"])
```

`rl.compile_brief(path)` returns the standard plan with CSV paths relative to the TOML file. Its comparison has no automatic editorial exception. `rl.draft("data.csv", "2026-01-31", article="brief.md", percent=True)` returns TOML text. Configuration and registered claims must fit memory. CSV reads and article scanning are streamed. `--unit-bytes` bounds one input line or record. For large outputs use the core JSONL commands.

## Table positions and focused output

For a whole-table rank, use the [rank guide](rank.md). A claim with no `rank` binding always checks the value. The CSV decoder rejects missing mapped headers, embedded NULs and quotes inside bare fields. Quote the whole field and double embedded quotes. A CSV cached under earlier rules is rechecked on the first new run or resume. Recheck the plan before treating historical results as current. Keep a backup of an old ledger before upgrading.

For a private queue, request `--attention` or `rl.attention(rl.brief(path, work))`. A completed response includes every review and hold. A blocked response without `items` still carries its exit code and hold reason. Do not forward local reports to shared logs.

## Scripted installation check

```sh
python3 -IB scripts/first_run.py /path/to/reckonlint-0.1.0rc4-py3-none-any.whl --sha256 "$APPROVED_SHA256"
```

Use a trusted wheel and an expected digest from a trusted release record. This creates a temporary venv, times local installation, the initial report and correction, then checks strict mode and a reconstruction. It requires Python including venv and ensurepip. It also replays both update pairs through the installed PR command, checks local summary files and tests proposal generation and overwrite refusal. It measures the machine path only. For real setup effort use the [field protocol](field-trial.md).
