# Check a data and article pull request

Start with a **local** checkout pair. There is no published Action or registry dependency in this recipe. The CLI has no network client. The workflow uses GitHub's own source checkout and Python setup.

## See the decision first

From the extracted source, run `python3 -B -m reckonlint trial practice --text`. The numbered folders are complete example checkouts. Copy neither private data nor an entire build tree into an untrusted pull request.

```sh
python3 -B -m reckonlint pr practice/00-base practice/01-stale
python3 -B -m reckonlint pr practice/00-base practice/01-stale --public
```

Both return **1**. The first reports the counts and reason. The second names `brief.md` line 3 and the selected evidence value. The historical quote on line 4 stays. Try `practice/02-fixed` as the second path to get **0**. The trial's second pair uses a synthetic update. You can use these commands with a local CI system without any GitHub integration.

## Stage a reviewed wheel

Use an empty destination and a digest verified independently by a maintainer. From the source root with the matching rc4 wheel in the parent directory, run

```sh
python3 -IB scripts/prepare_ci.py ../reckonlint-0.1.0rc4-py3-none-any.whl \
  --sha256 "$APPROVED_SHA256" --out ../article-check
```

This creates exactly two files, a pinned wheel under `tooling/reckonlint/` and `.github/workflows/reckonlint.yml` with the SHA-256 filled in. The release kit includes that pair under `integration/`. Use the pair or stage it yourself. The [raw template](reckonlint.yml) intentionally fails without a pin.

- Add `--example` for a local practice directory with a deliberately stale sample. The starter includes its ONS terms and local projection digests. Review the files, then make two independent copies for `pr`.
- Add `--public` only to select the opt-in mode. With `--example` this also installs a policy for that public example. On a real project supply your own protected policy. A command flag alone reveals no locations.
- For your project, first [register one sentence](../../docs/brief.md). Keep the two reviewed files separate from the sample. Review the registration, dated data and workflow on a protected base before relying on the check. Never run a tool, workflow or adapter supplied by the incoming change.

The usual root contains `reckonlint.toml`, your registered Markdown and immutable CSV files. The file layout inside the repository must agree with the registrations. Use the pinned workflow in its original location. Changing its name also changes what the built-in comparison protects.

## One editing cycle

1. Bind each whole numeric literal to its **row** and **edition** in the [brief registry](../../docs/brief.md). Complete the source, permission, scope, exclusions, evidence and coverage fields. Pin every CSV, including old ones. A draft has no implicit authorization. Run `reckonlint brief --text` on a stable local export.
2. Compare two separate, non-nested exports with `reckonlint pr BASE HEAD`. A normal prose edit, a moved marker or a corrected number can pass. Deleting a marker, rewriting a historical CSV, editing a claim and its marker together or replacing a plan cannot pass under the original gate.
3. Review a failed article **locally** with `reckonlint brief HEAD --text`. Fix the literal or investigate the rule. Do not move a dated quote to the current release just to silence a flag. Use `--strict` on `brief` to see the underlying change after the edit.
4. Run the pair again in a fresh job. A clean check covers only the declared inputs and registered claims. It does not discover new assertions, a missing citation outside the registry, unregistered files or a change to a remote source.

### If the article gives a position

A printed position can use the same `pr` command. Start with [the rank registration](../../docs/rank.md) and the [CLDR article](../cldr/brief.md). Copy the two dated population CSVs, `reckonlint.toml` and `brief.md` from `examples/cldr/` to each of two new sibling directories. Run `reckonlint pr BASE HEAD` with those directories. Expect one review even with identical directories because the live position in the example is stale. Change only line 3 of the head article from `165` to `167` and run again. The dated quote stays at `165`. Keep the approved cohort size, ranking method and tie count on the base. Missing coverage must be resolved before approval. Use the separate frozen plan below for other calculations.

## Next month

This conservative route assumes one reviewer can approve an exact input **before** the PR moves the window. It costs one separate metadata review per new release. If your team cannot do that, keep the reviewer step local and use `brief` with your own approval process.

1. In a trusted local data preparation directory, create the new projection at its **final relative path**. Example with an installed wheel

   ```sh
   reckonlint draft series-2.csv --date 2026-11-12 --out reckonlint.next.toml
   ```

2. A maintainer checks the date, revision, hash, rights, completeness, fields and coverage by hand. Complete the evidence and set completeness only after review. Only reuse the registry's scope and rights if they still apply. Describe changed fields in the new edition's `scope` overlay. A changed permission, mapping or registration needs a separate registry review. See the [exercise registration](../../reckonlint/starter/reckonlint.toml) for full metadata.
3. Establish only the reviewed `reckonlint.next.toml` in the trusted base. Keep the new CSV outside that base. A PR introducing or changing its own approval gets **hold**, even when the author is a maintainer. An approval is a governance decision in the repository, never a self-approval by this CLI. Start with a visible advisory check. If all changes require an automatic green result, this two-step approval process needs a separate trusted governance path before adoption.
4. In the proposed checkout add the exact CSV. Generate the proposed registry from the old registry and the reviewed next stanza.

   ```sh
   reckonlint advance --out proposed.toml
   ```

   Inspect the diff. Only the two comparison dates and one appended edition should change. Use ordinary double-quoted dates on separate lines. Replace `reckonlint.toml` with the reviewed proposal and remove the consumed `reckonlint.next.toml` in this checkout. The command itself never replaces a file. An approved new CSV arriving without the window change holds the check.
5. Check `reckonlint pr BASE HEAD`, edit the affected sentence and rerun. The previous `after` becomes `before`. All prior files, bindings, rights and definitions remain pinned. A note change may still require a separate decision even with matching digits. There is no suppression comment or automatic grant.

To see the same operation without editing your own files, run `reckonlint advance practice/02-reviewed --out proposed.toml` after the trial. Compare the new file with `practice/03-revision/reckonlint.toml`. The date in 2099 is fictional.

## Choose exactly what a reviewer may see

The normal step writes a Markdown job summary and a compact status line with counts and a fixed diagnostic category. It emits no article text, claim IDs, row IDs, paths, dates or source values. This statement covers the checker. GitHub and checkout/setup steps may log repository and execution metadata.

For **already public** data only, the workflow must use `--github --public` in place of `--github --counts` and the trusted root must contain an unchanged `reckonlint-ci.toml`. Example

```toml
schema = "reckonlint-pr/1"
[publish]
aug = {file = "brief.md", show = "value"}
first = {file = "brief.md", show = "location"}
```

Each listed key must match a protected claim and its exact Markdown file. Unlisted items stay private. The series must declare permitted reuse. The reviewer is responsible for publication permission. A value is the normalized **evidence** number for a mismatching literal, never the proposed prose or its submitted number. It is omitted on scope or population flags, long representations and holds. Use `location` if the number must stay out of the output.

Review output for the sample includes

```text
::error file=brief.md,line=3,title=ReckonLint::Check the marked number against the selected edition. Expected 0.0%25.
```

Paths use the repository root at the proposed revision, without the checkout prefix. Line numbers start at 1. Public paths must be NFC, within 180 UTF-8 bytes, with letters, numbers, dots, single slashes, underscores or hyphens and a Markdown suffix. A summary uses at most 16 KiB and one step emits up to 10 error annotations. Counts include **all** reviewed items and disclose how many have no annotation. A line outside GitHub's visible diff might be visible only in the summary or check. Inspect the local report for the complete list.

## Mark a rank directly

For a stable, complete table the [rank binding](../../docs/rank.md) connects the calculated position to a Markdown line. Add the reviewed rank rule to the base. A stale position can then generate an approved annotation and an exact edit can pass on the next commit. Only the base policy can opt in to public details. Tie or cohort changes require separate review. A wrong table size holds the result. The `brief --attention` output is for private local diagnosis only.

## Add rank or definition checks

Place a reviewed [full plan](../../docs/contract.md) at `reckonlint-plan.json` in both roots. You can use it alone or alongside the brief. Keep the plan byte-identical. Use complete evidence and scope, inline rows or local paths. Existing files must be identical to the base. A new after-side file absent on the base needs a base-approved SHA-256 in the plan. No previous object store is consulted.

For a local example copy [the population plan](../cldr/population.json) under that name and both `population-*.csv` files from [CLDR](../cldr/README.md) into each root. Keep the source attribution. Expect 8 checks, 4 reviews. The value for RE stays fixed while its rank moves. Run `reckonlint check HEAD/reckonlint-plan.json --work local-ledger` to inspect the full comparison locally.

This is a **frozen regression comparison**. It emits counts only. It does not infer article edits for a formula or promote a new plan. A plan with a known rank change will keep reporting review until maintainers review and rebase their comparison. Do not use that fixed example as a permanent required green check.

## Trust and runner limits

- Run on every pull request. No path filters, ignored failures, privileged trigger, posted comments, persistent credentials, shared caches or uploaded artifacts. Use an ephemeral standard hosted Linux runner, read-only repository contents, no custom token and no secrets. Pins are full commit IDs. Review them before updates. Review the wheel, checksum and workflow together. Keep a previous trusted bundle for rollback.
- Compare the event's exact base SHA and **head SHA**, independent of the merge result. A manual dispatch compares the selected revision to itself. Dispatch only reviewed revisions. Recheck on a current base before merging. Fork approval, conflicts, cancellation, platform limits or workflow changes can prevent execution. A missing job is not a passing result. Do not assume a local run proves the hosting service ran it.
- The comparison can flag changes to its own template path, policy and wheel **only when the original gate actually runs**. A PR can edit a workflow. Protect the workflow, approvals, tool, extractor and registrations with independent review or repository rules. Review proposed workflow changes before letting untrusted code run. No local program enforces repository governance.
- Article checks use explicit source markers, plain prose, UTF-8 and LF or CRLF. Common partial numbers, code fences, inline code, comments, ambiguous controls and misplaced markers are rejected. This is not a general Markdown renderer or a guarantee of visual visibility. Avoid raw HTML, nested code and complex markup around a claim. Input trees must be stable and free of links along registered paths. Review rendered text separately.
- The example gives the whole job five minutes. The checker has a 90-second cooperative budget, a 120-second outer timeout with a 5-second grace period, 1 GiB of virtual address space and 4 MiB per configuration or input unit. The last two are adjustable runner guards, independent of total corpus size. Slow or large jobs can stop without a summary. Examine resource use and retry safely. A fresh local ledger is created for each PR. For resumable batch work use the [persistent CLI](../../docs/operations.md).
- GitHub commands expect an empty, regular, absolute `GITHUB_STEP_SUMMARY` file provided by the current step outside both checkouts. Use one invocation per step. If this file cannot be recorded, the checker returns 3. Runner-side display and upload can fail independently. Use the process status as the primary result.
- Public repositories on standard GitHub-hosted runners qualify for free use under the linked billing guidance. Verify your own plan and repository settings. Local checks require no hosted service.

### Status codes

| Code | Meaning | Next action |
|---|---|---|
| 0 | All registered checks passed | Review coverage and surrounding language |
| 1 | Editorial or calculation review | Inspect flagged claims and rerun after edits |
| 2 | Hold, no trusted coverage, changed approval or incomplete evidence | Resolve the missing authority, evidence or resources |
| 3 | Invalid input, digest mismatch, unsafe path or runtime failure | Repair the export or runner and rerun |

For local JSON, check both the process status and `exit` in `reckonlint-pr-report/1`. `checked` includes `calculated`, the number of full-plan assertions. `matched_update` counts already aligned latest literals. `review` and `hold` are disjoint item counts. `omitted` counts reviews without a public annotation. Early holds and errors can have zero item counts. The fixed `reason` string helps diagnosis. Do not interpret missing results, zero counts, interruptions or a previous run as success. `--github` writes a separate summary plus a status line and optional commands.

[Commands and summaries](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands) · [Check annotation limits](https://docs.github.com/en/rest/checks/runs) · [PR events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) · [Workflow and filter behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) · [Security](https://docs.github.com/en/actions/reference/security/secure-use) · [Billing](https://docs.github.com/en/actions/concepts/billing-and-usage)
