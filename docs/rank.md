# Keep an edited ranking in sync

Use this when one article cites both a live position and a historical position. For a complete table with one value per key, add an explicit rank rule to a [brief](brief.md).

```md
Today it ranks <!--rl:place-->165<!--/rl--> in the supplied table.
In the earlier edition it ranked <!--rl:then-->165<!--/rl-->.
```

```toml
[claims]
place = { row = "RE", edition = "latest", rank = { method = "competition", tied = 1, size = 258 } }
then = { row = "RE", edition = "2024-04-17", rank = { method = "competition", tied = 1, size = 258 } }
```

The existing [CLDR article](../examples/cldr/brief.md) and [complete registry](../examples/cldr/reckonlint.toml) use this pattern. Run the examples from the extracted folder. Choose fresh scratch directories.

```sh
python3 -B -m reckonlint brief examples/cldr --work audit-a --text
python3 -B -m reckonlint brief examples/census --work audit-b --attention
```

Both commands intentionally exit 1. The two historical source pairs exhibit opposite changes.

| Input | Current amount | Position | First edit |
|---|---|---|---|
| CLDR territory field RE | 787584 → 787584 | 165 → 167 | Line 3, rank |
| [Census state 36](../examples/census/README.md) | 20002427 → 19947809 | 4 → 4 | Line 3, amount |

The sample articles and mistakes were written for this exercise. RE is one code in a mixed CLDR list, with no common population date. Census uses one estimate date across two releases. In each article the quotation on line 4 remains tied to its own edition. The control on line 5 needs no edit.

## Rules that matter

- `row` identifies the target. The cohort is **the whole CSV**, descending by exact value. Select one comparable measurement per key upstream. No implicit filtering, tie breaker, sorting by input order or numeric rounding. Every rank needs a reviewed SHA for every selected input. Use `suffix = ""` and mark only a positive integer.
- `size` is the independently checked number of rows, applied in each selected edition. A mismatch holds the rank even when the shown position is correct. It cannot prove that a same-size roster is complete or legitimate. Check its identities and source scope. Membership changes still require human review. Use a full plan for changing universes or multi-column selection.
- `method` is `competition` for 1, 1, 3 or `dense` for 1, 1, 2. `tied` counts **all** entries sharing the target's value, including the target. A new tie, footnote, scope change or altered cohort cannot clear on a numeric edit alone.
- `draft` always proposes direct values. Review and write rank declarations explicitly. In a PR, protect both the registration and edition approval separately. A plan with `expected_size` requires this release or a compatible newer engine. Older registries without these fields retain their meanings.
- The raw engine reports a changed rank after a successful edit. With fixed scope, roster and tie count, the article gate recognizes an exact latest edit as `matches_update`. Use `--strict` for every underlying change. `resume` and `check` operate on raw plans. Rerun `brief` to evaluate the current article.

## A private review queue

`brief --attention` returns `reckonlint-attention/1` JSON with all review and hold items, the job ID, inspected and registered counts, and totals for the resolved items. It can reveal names, values and paths. Protect it as local material. `pr` retains its counts-only default. A missing `items` field, hold, non-current job or unfinished phase is never a clean result. Exit 3 indicates a bad input or runtime failure. Always read the exit status. Reopen the full report with `brief` or use `trace JOB CLAIM --work DIR` with the recorded job to inspect evidence.

No matching algorithm verifies unmarked prose, a statement's meaning, the accuracy of a publication date or upstream certification. If the prose can be generated entirely from a tested computation, consider generating it. A [paired benchmark](paired.md) includes a small dedicated alternative for simple tables.
