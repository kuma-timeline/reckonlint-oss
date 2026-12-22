# What the measurements establish

The main use case is a maintained assertion with an explicit population and a rule. A fingerprint is a strong alternative when the only question is whether anything changed. Test both on the kind of errors that matter in your project.

For the current PR checker, run `python3 -B -m unittest tests.test_pull tests.test_feedback tests.test_staging` and the [scripted install](brief.md#scripted-installation-check). The examples exercise local jobs, public projections and simulated changes. They do not measure a hosted runner, outside users or reading time. The performance figures in older receipts do not describe the PR workflow.

For the preceding article adapter and fixed finite comparison see [the rc2 checks](release-checks.md). The observations below are retained development measurements for 0.1.0rc1. All runs were local. They establish behavior on specified inputs. They cannot establish adoption, accuracy on arbitrary data, human productivity, model accuracy or total cost. The checked-in [JSONL records](../benchmarks/results/) include native verdicts, counts and timings.

## Start with two released datasets

[The CLDR examples](../examples/cldr/README.md) cover 17 assertions against past releases of the same upstream project. Six of nine display-name checks and four of eight numeric checks need review. In the numeric table, BT and GY overtake RE while the quoted RE amount survives. In the display-name files there are 11 edited, inserted or missing labels, and all three JP values stay the same.

The tests use literal map inspection and independent numeric enumeration. Check the data rights, projection method, coverage and reference dates in the example before interpreting these results. The separate [two-page Docling example](../examples/docling/README.md) uses generated data exported by a real converter library.

### How this repository uses the checks

The [README check](../examples/check_readme.py) reads the actual introductory paragraph and table. It generates 12 assertions about the two cited releases, including numbers that appear in two places and a check that the target holds a unique position. The data is pinned on both sides. A transcription mistake should trigger an expectation mismatch without a source edit. The [test](../tests/test_readme.py) changes a rank and one table cell in memory, verifies both line references and checks that a broken template fails. This exercises maintenance of the article, using the same upstream example. It supplies no independent user count or extra accuracy sample.

## Signals and their limits

The comparison uses the first 18 of [30 authored regression pairs](../tests/cases.py) with known answers. They include new members, absence, scope, periods, group assignments, units, prior corrections, deletion, ties, duplicate keys, changed thresholds, outages, withdrawal and invalid arithmetic. A positive means **inspect**, including uncertainty. There are 16 positives and two clean controls. The five unknown outcomes in the typed evaluations include one outage. A binary hit does not establish a correct explanation.

| Local method | Review hits | Missed | False alerts | Clean controls passed | Unmapped |
|---|---:|---:|---:|---:|---:|
| Whole ordered source plus context | 16 | 0 | 2 | 0 | 0 |
| Sorted rows | 11 | 5 | 1 | 1 | 0 |
| Sorted selected rows | 11 | 5 | 0 | 2 | 0 |
| Selected rows plus context | 16 | 0 | 0 | 2 | 0 |
| Full rule evaluation | 16 | 0 | 0 | 2 | 0 |
| Incremental rule evaluation | 16 | 0 | 0 | 2 | 0 |
| DocPull, previous passages | 9 | 7 | 0 | 2 | 0 |
| DocPull, passages and scope | 13 | 3 | 0 | 2 | 0 |
| research-diff, supplied input metrics | 4 | 6 | 0 | 2 | 6 |
| research-diff, supplied derived metrics | 6 | 4 | 0 | 2 | 6 |

The typed runs also matched every expected old value, new value and seven-way classification. They made 36 and 34 evaluations respectively. A context-aware fingerprint is cheaper on this small task. It also gets the binary decisions right. The [12 boundary cases](../benchmarks/boundary.py) deliberately test where this stops working. It flags five harmless changes, including offsetting edits. It misses three persistent problems, including an unsupported assertion on unchanged data. The typed engine agrees with all 12 labels, including a member replacement with an unchanged total. These cases were designed with the implementation in mind. They are unsuitable for estimating an error rate in the wild.

### Reproduce and inspect the mappings

```sh
python3 -B -m unittest discover -v
python3 -B benchmarks/boundary.py
python3 -B benchmarks/compare.py
```

The benchmark programs using `resource` assume Linux. Keep assertions enabled. [The adapter code](../benchmarks/compare.py) exposes its projections and reports unmapped cases separately. Use `python3 -B benchmarks/compare.py --with-tools` in an isolated environment with the indicated optional versions. The supplied [comparison log](../benchmarks/results/comparison.jsonl) retains each native verdict. It uses different interfaces with different responsibilities.

- A sorted-row fingerprint ignores order. The scoped variant filters the population first. Context adds availability, completeness and the scope fields. A changed key, a changed quote and a changed answer are distinct signals.
- [DocPull 6.12.0](https://github.com/raintree-technology/docpull/blob/main/docs/context-dependencies.md) ran `citation_impact` locally with semantics disabled. The adapter cites every old row as a sentence, or the header for a rowless table. A second run cites the header and each scope sentence too. Any status other than `valid` counts as review. A new row can change rank while every old quotation survives. The development environment could not resolve the complete dependency set. The exercised module used its wheel and the imports needed for this path. Its full application, fetchers and optional models were not evaluated.
- [research-diff 0.7.2](https://github.com/simplifiedmachine/research-diff) ran `evidence.build` on expectations for previously recorded scalars. A second run receives derived answers from the independent reference code. An outcome other than `supported` counts as review. Of 12 mapped pairs, ten require inspection. Six have unavailable, invalid, ambiguous or missing metrics in the projection. Supplying derived metrics already performs part of the work.
- A stronger integration could pass computed ranks, condition signatures, coverage and review verdicts to an existing dependency graph. The measurements cover only these local adapters. See also [Ethos](https://github.com/docushell/ethos) and [OpenWiki](https://github.com/langchain-ai/openwiki) for related approaches. No execution comparison was made with those projects.

The comparison was repeated in a Python environment with socket access blocked for the adapters and 13 importable distributions. For exact versions see [optional imports](../THIRD_PARTY.md). With independently obtained wheels, an isolated virtual environment and no private data, the API-only reproduction can use `python -m pip install --no-index --no-deps /path/to/adapter-wheels/*.whl` with exactly that set. This deliberately incomplete installation is for this test alone. Follow the upstream projects' installation guides for actual use.

Elapsed time in each comparison process includes adapter work and local filesystem costs. Import setup, execution pathways and retained files differ. Memory reports include the Python process. Treat the log as an audit aid. It cannot rank whole applications.

## One maintenance check on real interpreters

The runtime's standard-library-only policy gives us a second, independent data source. The [maintenance recipe](../examples/check_stdlib.py) extracts absolute import roots and binds each name to the lines that use it. It checks membership in [sys.stdlib_module_names](https://docs.python.org/3/library/sys.html#sys.stdlib_module_names) for both editions. It counts a name only once even when multiple files import it.

On Linux, the CPython 3.12.16 catalog contained 301 names. The 3.13.5 catalog contained 290. Independent set subtraction found 11 additions and 22 removals. All 27 names used in this project's runtime remained present, so all 27 after-side results were reusable. A separate two-line control used `json` and [the retired `cgi` module](https://docs.python.org/3/library/cgi.html). Only line 2 was flagged. The catalogs and the package are real. The two-line file was created deliberately.

With both interpreters available, use a fresh temporary directory. The last command returns 1.

```sh
D=$(mktemp -d)
python3.12 -IB examples/check_stdlib.py --save "$D/previous.json"
python3.13 -IB examples/check_stdlib.py --before "$D/previous.json"
printf 'import json\nimport cgi\n' > "$D/consumer.py"
python3.13 -IB examples/check_stdlib.py --before "$D/previous.json" --file "$D/consumer.py"
```

Keep snapshots local and trusted. A digest helps detect accidental damage. Recreate the snapshot to verify its origin. Observed catalogs may differ across builds or releases. The example parses a supplied file without executing it. It counts ASCII roots, including those in guarded code, skips relative imports, and does not resolve dynamic imports, submodules, local shadowing or availability on a particular platform. It is only useful when every static external root you select is supposed to be in the standard library.

## Recalculation, recovery and registration

[The seeded reference](../tests/test_properties.py) enumerates selected IDs and uses independent arithmetic for values, ranks, thresholds and ratios. For each seed it compares 46 old values, new values and verdicts against a full snapshot, a sparse patch and an evaluation with caching disabled. It also checks the entire normalized results against one another. The [extended run](../benchmarks/results/properties.jsonl) covers seeds 2400 through 2655, a total of 11,776 assertions compared in each of three modes. The three engine modes share the decoder. The reference calculation works on the generated logical rows. A SQLite rebuild tests an additional failure mode.

```sh
python3 -B -c 'from tests.test_properties import check_case; print(sum(check_case(i) for i in range(2400,2656)))'
python3 -B -m unittest tests.test_recovery tests.test_delivery tests.test_cli -v
python3 -B examples/emit.py --articles 1000 > articles.json
python3 -B -m reckonlint check articles.json --work .reckonlint-articles
```

Use a new output path. The last command returns 1. The [registration run](../benchmarks/results/registration.jsonl) emitted 1,000 rules from structured articles, rechecked ten changed results, reused 990 and verified all 1,000 by replay. Those article objects already contained their expected amounts, source keys and years. Preparing trustworthy keys, completeness declarations and definitions can dominate the real cost. Measure it with the [field trial protocol](field-trial.md).

## Assistant input and delivery

The [script](../benchmarks/context.py) runs the same declared plan in two new directories. One workflow reads `check`, `report --changes` and `trace --changes` for each flagged rule. The other reads `check --packet-budget N`, then `ack` and further `packet` calls as required. It verifies the flagged IDs, reasons, answers, rule, old and new scope, source hashes and group counts. A bounded preview omits some rows. Follow-up investigation would add cost. A report without witness samples can be shorter still.

The table counts stdout with `o200k_base`. Inputs count the plan and each distinct file path once. All packet totals include receipt output. Command counts include receipts. The two budgets are **12,000 and 64,000 UTF-8 bytes per response**, independent of token counts.

| Case | Flags | Inputs | Changes report alone | Check plus traces | Packets 12k | Packets 64k | Processes, traces / 12k / 64k |
|---|---:|---:|---:|---:|---:|---:|---|
| Fictional demo | 3 | 1,715 | 1,439 | 4,885 | 2,301 | 2,301 | 5 / 2 / 2 |
| Display names | 6 | 21,500 | 2,610 | 11,366 | 5,376 | 5,188 | 8 / 4 / 2 |
| Numeric table | 4 | 10,776 | 1,974 | 57,916 | 4,299 | 4,109 | 6 / 4 / 2 |
| Docling export | 3 | 6,829 | 1,339 | 6,033 | 3,895 | 3,895 | 5 / 2 / 2 |
| 1,000 documents, one group | 1 | 567,875 | 454 | 15,862 | 1,499 | 1,499 | 3 / 2 / 2 |
| 1,000 documents, ten groups | 10 | 567,872 | 4,563 | 28,615 | 13,402 | 12,860 | 12 / 8 / 2 |

At 12k, the numeric example and the one-group case both used under one tenth of the trace workflow's tokens. The small demo used **more** than the complete input. Wider packets reduced process calls on the ten-group case from 12 to two. Combining subprocesses in a shell, using the Python API or asking for more traces changes the comparison. A process count is not a measure of model turns. No model, subscriber quota, answer scoring or human timing was involved.

```sh
python3 -B benchmarks/context.py
python3 -B benchmarks/context.py --budget 64000
```

The default reproduces byte counts without a tokenizer. For tokens use `tiktoken==0.14.0` and `--o200k-cache PATH`. Put the authorized [encoding file](https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken) under that directory with the name `fb374d419588a4632f3f557e76b4b70aebbca790`. The script checks its SHA-256 before use and blocks network fallback. See [12k](../benchmarks/results/context.jsonl) and [64k](../benchmarks/results/context-64k.jsonl) for per-command bytes, tokens and wall time.

## Scale and delivery receipts

See [scale measurements and reproduction](scale.md) for the two distributions, storage costs, restart boundaries, delivery test and benchmark revision details.
