# How much work moves off the assistant?

These are retained **0.1.0rc1** measurements on generated registers. The article adapter was added later. The [archived CLI bytes](../benchmarks/results/rc1-cli.txt) are a non-executable test input for the two historical receipts that identify the CLI. The audit hashes that text, the unchanged query and packet modules and four historical modules stored as plain text beside it. Only archived measurements use those historical bytes. A fresh comparison checks current code. See the [current editorial benchmark](paired.md). Current runs use the installed code. See the [separate rc2 checks](release-checks.md).

These are single runs on generated registers. Every number below comes from an offline run on Linux x86-64 with Python 3.12.16 and SQLite 3.55.0. Nine CPUs were visible. The host was shared, other checks ran concurrently, and each engine job used a single Python process. These timings are observations under load. There are no network, OCR, PDF rendering or model calls in the checks.

## One command, one unresolved editorial decision

A [fresh CLI run](../benchmarks/results/one-200k.jsonl) started without a journal. The local plan, base and patch occupied **165,906,590 bytes**. A single `check --packet-budget 12000` invocation captured 200,000 logical documents with 2,000,000 blocks, checked 100 registered sums and returned the one changed sum. It went from **900,729,220 to 900,749,220**. The program reused the prior assessment for the other 99 after checking the edits. It had to compute their initial values.

- The first response took **808.07 s** and occupied **4,067 bytes** or **1,469 tokens**. The first subprocess reached 46.45 MiB maximum RSS. Its workspace after inspection and receipt occupied 600.52 MiB.
- The short path includes the check and explicit receipt. Its two process outputs totaled **1,522 tokens**. The full inspection path reads a cached summary, a change report and a complete relevant change trace. Its three outputs totaled **2,800,204 tokens**. A report alone took **458 tokens**. Choose it if you already have the evidence.
- The packet contains the rule, scope, versions, digests and **two** current witnesses. It explicitly leaves **19,998** selected rows unquoted. It carries two examples of edits. The test opened the trace locally, reconciled all 20,000 edits by unique key and summed both sides independently. It checked the receipt queue again after acknowledgement. That diagnostic probe is excluded from both workflow totals.

These paths answer different levels of detail. Reading a change packet cannot replace a row-by-row audit. This is the favorable case of concentrated edits and a trusted, declared aggregation. The full inspection workflow provides a reproducible comparison. Individual users may follow other paths. Counts use `o200k_base` on standard output, including line endings. No model context was sent, and neither answer accuracy nor saved human time was measured. See [six smaller tasks](evaluation.md) for weaker results and cases where packets cost more.

## A larger cold run with separate volumes

The [large trial](../benchmarks/results/volume-million.jsonl) uses the same concentrated distribution, with **1,000,000 logical documents, 10,000,000 blocks and 100,000 edited keys**. The single check processes 829,473,763 input bytes in 1,131.45 s on an empty ledger. It flags one of 100 registered totals. The first packet uses 4,073 bytes or 1,453 tokens, with 99,998 selected rows explicitly unquoted. The packet and receipt total 1,503 tokens.

We used separate storage for the temporary synthetic source and the journal. Input generation placed 1,572.89 MiB on a RAM-backed temporary volume, including a full updated file for the generator. The persistent workspace reached 3,041.59 MiB at the end. The check process reported 48.16 MiB maximum RSS. The controller that also tokenized a complete diagnostic trace reached 696.98 MiB. The RAM-backed files, OS cache, journal, process peaks and interpreter setup are separate costs. Do not size a machine from the CLI figure alone.

The diagnostic inspected all changed keys. After the staging files disappeared, a separate streaming reader rechecked both object digests, every input key and edit, and all 100 pairs of totals. The raw audit took 54.43 s. Total elapsed time including generation, tokenization, diagnostics and raw replay was 1,326.64 s. This extension tests a cold check plus an independent replay. The four timed update paths below were tested at up to 200,000 documents.

On two volumes with enough headroom, create both parent directories first. Use the same optional tokenizer cache as above if you want token counts.

```sh
python3 -B benchmarks/volume.py ./local/large --staging /path/to/temporary/volume --documents 1000000
python3 -B benchmarks/volume.py ./local/large --documents 1000000 --audit-only
```

The harness checks a free-space estimate on both devices. Also check available RAM when staging on a memory-backed volume. If interrupted after capture, inspect `reckonlint jobs --work ./local/large/trial/ledger` and resume the intended job in that workspace. Use `--audit-only` to check the completed import. Rerun from a fresh folder for uninterrupted timing.

## Four workloads

One logical document is one JSONL bundle of ten keyed blocks in a shared file. The file count is much smaller than the logical document count. The longer record profile adds 1,500 synthetic ASCII bytes per block. Every profile increments the values of all ten blocks in exactly 1% of documents. The changes affect either a single group or all 100. Each group has one sum assertion.

| Input and raw log | Blocks | Base bytes | Patch bytes | Edited keys | Flags | After results reused |
|---|---:|---:|---:|---:|---:|---:|
| [10k, longer records](../benchmarks/results/text-10k.jsonl) | 100,000 | 159,197,618 | 1,606,886 | 1,000 | 1 | 99 |
| [100k, one group](../benchmarks/results/cluster-100k.jsonl) | 1,000,000 | 81,977,018 | 968,776 | 10,000 | 1 | 99 |
| [100k, all groups](../benchmarks/results/spread-100k.jsonl) | 1,000,000 | 81,977,018 | 977,787 | 10,000 | 100 | 0 |
| [200k, one group](../benchmarks/results/cluster-200k.jsonl) | 2,000,000 | 163,954,115 | 1,937,551 | 20,000 | 1 | 99 |

The checks compared all 100 values before and after with an independently accumulated integer total for each group. All four update paths agreed on the complete normalized assessments within each profile. There were zero missed changed sums, zero unnecessary review flags and zero unknowns in this generator. This controlled arithmetic says little about undeclared real exceptions. The [regression set](evaluation.md) addresses a different question.

### Time in seconds

| Input | Initial, including restart | Patch | Patch, recalculate all | Replacement file | Recalculate all | Export |
|---|---:|---:|---:|---:|---:|---:|
| 10k, longer records | 67.496 | 4.066 | 39.241 | 73.574 | 88.719 | 0.032 |
| 100k, one group | 376.825 | 7.143 | 149.596 | 76.519 | 108.978 | 0.040 |
| 100k, all groups | 106.590 | 43.522 | 80.158 | 121.981 | 117.544 | 0.014 |
| 200k, one group | 214.816 | 8.677 | 173.666 | 157.226 | 203.122 | 0.014 |

1. **Initial** observes the base on both sides, pauses after one durable batch, then resumes in a separate process. The time is the sum of the two engine calls.
2. **Patch** captures the sparse delta, uses the base and recalculates only affected selections. **Patch, recalculate all** reuses that imported data and disables calculation reuse.
3. **Replacement file** imports the entire revised file, indexes and compares it with the base, then recomputes affected selections. **Recalculate all** uses those imported snapshots and evaluates all 100 groups on both sides. It still performs change detection.
4. **Export** serializes all 100 assessments from the incremental job to UTF-8 JSONL and hashes them in memory. It excludes writing to an external destination.

These stages run in that order, with export immediately after the patch. They have different cache and import costs. Times use `wall_s` around the operation, excluding fixture generation, interpreter startup and reference checks. The raw logs also include `cpu_s` and child process times. For the same 10,000 edits, the concentrated patch needed 7.143 s and the dispersed one 43.522 s. A dispersed edit can force every aggregate to run. A complete replacement may cost more than recalculating from already indexed inputs.

### Memory and space in MiB

| Input | Highest process RSS | Workspace after first run | After patch | After all checks | Sampled high for whole trial |
|---|---:|---:|---:|---:|---:|
| 10k, longer records | 50.03 | 355.14 | 359.16 | 715.56 | 1030.27 |
| 100k, one group | 47.46 | 295.29 | 300.64 | 605.30 | 776.92 |
| 100k, all groups | 47.71 | 295.29 | 300.60 | 605.29 | 780.96 |
| 200k, one group | 48.11 | 590.26 | 600.71 | 1219.03 | 1562.55 |

RSS is the largest individual process high-water mark in a profile. It excludes combined concurrent use, kernel cache and separate token measurement. Workspace includes retained raw objects and the SQLite journal. The whole trial includes fixture inputs, original and revised copies, patches, local objects, indexes, WAL and logs, sampled at about 250 ms intervals. The monitor can miss transients. The numbers count file lengths, excluding filesystem overhead and OS temporary files outside the trial folder.

Measure a representative subset before increasing volume. Row width, duplicated snapshots, source history, indexes, rule size, recovery copies and cross-group edits can dominate the cost. Use a private volume with extra headroom for verification and backups. The generator's free-space estimate protects the experiment. The application has no matching fixed corpus limit. Never infer retrieval traffic from the number of edited keys. You need an authorized upstream delta or you must still acquire and compare each entire new file.

## Many independent article claims

The [delivery run](../benchmarks/results/delivery.jsonl) started with 10,501 structured fictional articles and 2,151,488 bytes of generated rules. It checked four successive observations including a deliberately missed delivery, a reversal and full replay. Each of the two delivered review sets contained 106 distinct changes in four packets of at most 64,000 bytes. Each set survived an intentional repeated first page. Replaying a receipt did not advance the queue twice. The final full evaluation reproduced the same assessments and left no new pending item.

The complete sequence took 126.76 seconds. Peak process RSS was 91.63 MiB and retained journal size was 107.34 MiB. This run used the system's memory-backed temporary directory. Its workspace bytes consume temporary storage in addition to the process memory figure. The plan was prepared from structured objects. No journalist had to identify dependencies during this benchmark. The [field protocol](field-trial.md) accounts for setup separately.

## Reproduction

Use Linux, assertions enabled, and fresh directories. The full set can take hours. Run one profile at a time. Archive its `metrics.jsonl` before reclaiming scratch space. The small first command is a smoke check.

```sh
python3 -B benchmarks/scale.py ./local/small --documents 200 --distribution spread
python3 -B benchmarks/scale.py ./local/text-10k --documents 10000 --padding 1500
python3 -B benchmarks/scale.py ./local/cluster-100k --documents 100000
python3 -B benchmarks/scale.py ./local/spread-100k --documents 100000 --distribution spread
python3 -B benchmarks/scale.py ./local/cluster-200k --documents 200000
python3 -B benchmarks/one_request.py ./local/cold --documents 200000 --prepared ./local/cluster-200k
python3 -B benchmarks/delivery.py --articles 10501 --budget 64000
python3 -B benchmarks/audit.py
python3 -B benchmarks/audit.py --compare ./local/cluster-200k
```

Add `--o200k-cache PATH` to `one_request.py` for token counts with the [locally pinned encoding](evaluation.md). Without it the benchmark still checks verdicts, bytes and trace reconciliation. Its harness buffers the full diagnostic output to count tokens. The CLI itself can stream traces. For an interrupted scale run repeat its original command with `--continue-run`. A continued phase carries an explicit marker. Use a fresh directory for publishable timing of an interrupted trial.

The audit checks the supplied records against component hashes, expected counts, cross-mode digests and measured output budgets. It does not authenticate the publisher. A changed source tree may need new records. Keep prior results tied to the version that produced them.
