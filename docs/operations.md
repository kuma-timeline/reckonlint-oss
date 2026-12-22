# Local operation and recovery

Use a trusted plan, a private local directory and a source version that cannot change under your feet. Check current rights and coverage before every refresh. Keep a second verified copy when retention is permitted. The [contract](contract.md) defines what is checked.

## First run

The runtime uses Python 3.11+, SQLite with JSON functions, and the standard library. Run the commands below from an installed virtual environment. From a checkout, substitute `python3 -m reckonlint` for `reckonlint`. Use a new path for every HTML file.

```sh
reckonlint doctor
WORK="$PWD/.reckonlint-demo"
reckonlint demo --work "$WORK" --copy-plan sample.json --html review.html
reckonlint validate sample.json
reckonlint jobs --work "$WORK"
```

Use the 64-character `job` from a check or `id` from the jobs list. One POSIX shell example for the latest job is below. Pin the intended ID when working concurrently.

```sh
JOB=$(reckonlint jobs --work "$WORK" | python3 -c 'import json,sys; print(next(map(json.loads,sys.stdin))["id"])')
reckonlint status "$JOB" --work "$WORK"
reckonlint report "$JOB" --changes --work "$WORK"
reckonlint impact "$JOB" --work "$WORK"
reckonlint diff "$JOB" --work "$WORK"
reckonlint trace "$JOB" leader --changes --work "$WORK"
reckonlint verify "$JOB" --work "$WORK" --rebuild
```

`validate` checks structure only. `check` captures, parses and evaluates. An exact repeat reuses the stored job. A historical repeat never rolls the delivery head backwards. `--full` disables result reuse, reads both sides through the same decoder and preserves dimension indexes. For an independent audit use a separate workspace. Rebuild from captured bytes with `verify --rebuild`. It checks the assessment plus the journaled rows, source positions, bundle entries, dimension and change indexes against a fresh database. This can require space for another copy. Use the same per-record guard as the original import if needed, e.g. `verify JOB --rebuild --unit-bytes N --reserve BYTES --batch N`. Restart a paused verification with more resources. A rebuild does not authenticate the issuer, review notes, receipts or unrelated jobs. See the standalone reference arithmetic in `tests/test_properties.py` for a check independent of the engine.

### Outputs

| Command | Stream or effect |
|---|---|
| `check PLAN` or `resume JOB` | JSON summary, or a single bounded response with `--packet-budget N`. Both support `--html FILE --lang en` or `ja` and `--page-size N`. |
| `jobs` and `status JOB` | All job IDs in reverse creation order, or one report including phase, coverage, reused assessments, current head and pending deliveries. |
| `report JOB` | One JSONL assessment per rule. Optional `--claim ID` or `--changes` filters stdout. `--html` always renders all assessments in pages. |
| `impact JOB` | JSONL output labels and the claims that need review. An assertion without an `outputs` entry is still checked but supplies no edges here. |
| `diff JOB` | Edition metadata changes and changed keys. An unreadable edition supplies no row deletions. |
| `trace JOB CLAIM` | Private assessment, metadata and selected records. With `--changes`, return metadata and all relevant edits. A duplicate key is unresolved and only a representative record is displayed. Check the captured input for other occurrences. |
| `packet JOB` and `ack JOB RECEIPT` | Prepare whole review units and record successful delivery locally. No automatic remote transfer. |
| `review JOB CLAIM defer --note "..."` and `reviews JOB` | Append or list independent review decisions. Other choices are `confirmed` and `needs_edit`. A receipt and a human decision are tracked separately. Avoid secrets in command-line arguments. |
| `verify JOB` and `backup NEW_DIR` | Check raw hashes plus SQLite integrity, or create a checked workspace copy including history and any restricted records. |

The exit status of `check` and `resume` is 0 for a clean machine assessment, 1 for a review signal, 2 for unknown, a historical or fenced job, insufficient space, a paused run or an oversized first packet, and 3 for input, usage or runtime errors. A user interrupt normally returns 130. `demo` expects its three signals and returns 0 on that pattern. A successful report or trace command does not imply a clean job.

### Assistant delivery

```sh
reckonlint check sample.json --work "$WORK" --packet-budget 12000
reckonlint packet "$JOB" --work "$WORK" --budget 12000
```

Either command can supply the first packet. The second command repeats pending content until receipt. The first includes an overview. Budget counts canonical UTF-8 plus the final LF. Page boundaries can differ with the overview. The queue prioritizes withdrawal and review, outage, unresolved evidence and then other changes. `--all` also offers never-sent unchanged assertions. New semantic evidence replaces older pending content and points to an unacknowledged predecessor when present. An abandoned import cannot replace the last completed delivery queue. Maintain stable claim IDs across runs. A rule omitted from a new plan is outside the new report. Resolve its outstanding reviews before retiring it. Old traces remain inspectable until erased by the operator.

A packet contains the rule, result, conditions, source hashes, sample locations, counts and digests for larger sets. `unquoted` counts unsent witnesses, `more_changes` indicates additional edits and `other_fields` marks omitted auxiliary columns. For a stable rank target, crossings take priority in the preview. Follow the trace before drawing conclusions that require all records. Missing or non-permitted rights withhold source content. Incomplete and withdrawn data return a hold. IDs, decisions and the report itself can still be sensitive. Never send them to an outside service without authorization.

If `blocked` is true, the first whole item exceeds the budget. Increase the budget to at least `required` if appropriate or inspect locally. If even the empty envelope cannot fit, the CLI reports an error. Acknowledge only after the intended recipient has safely obtained the entire response. Use the receipt for that exact job.

```sh
reckonlint ack "$JOB" "$RECEIPT" --work "$WORK"
```

Duplicate receipt writes are idempotent. `remaining` excludes the items just offered, which stay pending until ack. `pending` counts the normal review queue. The next packet can omit a previously received assessment if the semantic result, declared rule and rights are identical. New review reasons and an unacknowledged reversal remain deliverable, even when the current answer matches the last acknowledged value. Check `diff` for edition-only changes. Packets reduce input only when the selected evidence is small enough. Hidden model instructions, message wrappers and a tokenizer's output budget are separate costs.

### Python surface

```python
from pathlib import Path
import reckonlint as rl

work = Path(".reckonlint-project")
out = rl.run("sample.json", work, batches=1)
while out["phase"] != "done":
    if "space" in out["paused"] or "unit-bytes" in out["paused"]:
        raise RuntimeError(out["paused"])
    out = rl.resume(work, out["job"], batches=10)
job = out["job"]
for item in rl.results(work, job, changes=True):
    print(item["id"], item["state"])
envelope = rl.packet(work, job, budget=12000, overview=out)
# A trusted application calls rl.acknowledge(work, job, envelope["receipt"])
# only after a successful transfer and only for a nonempty packet.
```

`run` also accepts a dictionary with `root=Path(...)` for relative files. Available generators include `jobs(work)`, `impact(work, job)`, `deltas(work, job)`, `trace(work, job, claim, changes=False)` and `reviews(work, job)`. Other entry points are `validate(plan)`, `status(work, job)`, `review(work, job, claim, decision, note)`, `verify(work, job, rebuild=True)` and `backup(work, new_dir)`. `packet` accepts a local tokenizer callback such as `meter=lambda s: len(encoder.encode_ordinary(s)), unit_name="o200k_base"`. A custom meter remeasures whole envelopes. Only use a trusted local function.

### Multiple projects

```sh
reckonlint batch examples/batch.jsonl --work .reckonlint-batch
```

An empty queue is rejected. Each JSONL entry is a `project` plus a relative `plan` or a captured `resume` job ID. Order the lines by priority. The command streams outcomes, keeps other projects runnable after an input error and returns the highest exit code. A batch root holds `p-PROJECT` directories. Separate processes can run distinct projects concurrently. One writer owns a workspace at a time. A backup, delivery or acknowledgment may require retry if a writer is active. Do not sync a live WAL database across devices.

## Restart and disk policy

This release candidate uses journal schema 4. It rejects other initialized versions. Start in a fresh directory. Keep older workspaces and their matching software for historical review. Local integer keys for indexes never replace the raw or decoded source identity in an export. Progress, source declarations and the full rule manifest are stored separately. A status check or a receipt does not validate all the rule bytes. Use `verify --rebuild` for an integrity audit.

- Before capture, `doctor` checks the required SQLite JSON functions (exit 3 if unavailable) and reports local disk space, visible CPUs and an estimate of available memory. Free space and device limits can change. The default disk reserve is the smaller of 2% of the volume and 512 MiB. Set `--reserve BYTES` to protect more free space.
- Use CSV or JSONL for large sources. Input files are captured in chunks. The reader journals input position, a CSV header when needed, normalized rows, indexes and checkpoint counts. A bundle is one resumable input record. A whole JSON array, JSON map or Docling document is one memory unit. The trusted plan and its rules must also fit in memory.
- The per-record safety estimate defaults to one thirty-second of available memory with a 32 MiB fallback on unknown hosts. `--unit-bytes N` can change this at restart. It is an encoded-size guard, not a hard RSS bound. The SQL cache, interpreter, decoded content, dense ranking levels, WAL, temporary indexes, output and backup require additional resources.
- `--batch N` controls commit size. `--batches N` and `--seconds S` are cooperative pause requests after capture. A record, one calculation or a large transaction can exceed a time budget. On hard interruption a transaction rolls back. Part of an assessment batch can repeat. Inspect `jobs` and `status`, then `resume JOB`. A completed capture no longer needs the original files. Before the manifest is committed, resubmit the original plan.
- After a structurally valid refresh starts, packets from the prior head are fenced. A failed capture can leave a hold. Correct the input and record a genuine new observation using a fresh capture timestamp or version. A previously known historical job cannot clear that hold. A withdrawn source remains fenced. Malformed plans rejected before staging create no observation. Never use their failure as proof of freshness.
- Use `backup` to a new path outside the workspace. Restore by using the copy as `--work` and recheck the required jobs before relying on them. A backup predating revocation cannot know later withdrawals. Reconcile current authority first. The tool performs no automatic remote backup, garbage collection or secure erasure. Retire local copies and exports under your retention rules.
- For an optional local MCP transport, see [the adapter](../examples/mcp_stdio.py). Run it in a trusted isolated environment with `mcp==1.29.0` and the installed wheel. The transport is stdio, fixed to a workspace and job supplied by the operator. It exposes counts and a pending packet. Preparing a receipt writes a local journal row. No tool accepts a path or performs ack. The host may transmit outputs, so use only authorized data.
