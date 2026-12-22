# A fair small-table comparison

**Question.** Which marked lines need an edit after the supplied release? Preserve dated quotations, the direction of the change, the source data and the Markdown. There are three hand-authored articles over real, pinned releases. Each has one revised assertion, a historical quotation and a clean control. These cases were chosen to illustrate the distinction. They do not estimate prevalence or real-world accuracy.

## Reproduce locally

From the source distribution, use a new output filename.

```sh
python3 -IB benchmarks/editorial.py --repeats 3 --log editorial.jsonl
```

Expect a JSON summary and 108 timing records, with the same nine marks per method per phase. The 108 repeats and stages are **not** 108 independent editorial tasks. Check the [decision key](../benchmarks/editorial-key.json) before running. Inspect the [harness](../benchmarks/editorial.py) and the [short check](../benchmarks/narrow.py). All numbers are recomputed locally. No network, packages, runner, model or account required.

1. Begin on one edition with matching prose. Each method consumes exactly the same article, source digests and TOML. Record registry size and number of marks as setup descriptors. Neither estimates authoring time. For the wheel path, [time installation separately](brief.md#scripted-installation-check).
2. Advance to the second published edition. Compare current and fixed claims independently. In CLDR a position moves while the field stays fixed. In the Census pair a field changes while the position stays fourth. The ONS article has a revised current rate and a stable month.
3. Repair only the flagged literal. In the final stage deliberately corrupt the dated quote. Both editorial changes are simulated. Check the exact action, line and both values for every claim at every stage. Any discrepancy aborts the run and preserves completed observations.
4. Compare a short recalculating script against the same editorial gate with full recalculation and with normal reuse. Fixture preparation is outside the timer. Rotate order across repetitions. Each stage starts a new interpreter. One ledger per method and case carries forward across stages within a repetition. The short script needs no ledger. It assumes the reviewed schemas, constant cohort, unique targets, plain Markdown and declared permissions of these fixtures. It does not implement provenance, changing conditions, CI trust controls or recovery. Do not use it on untrusted inputs.

## Read results

- `tp` and `fn` count required edits found or missed. `fp` and `tn` count clean assertions flagged or spared. Denominators count unique cases in a phase once. Exact edits count as resolved for this article gate. No blocked cases occur in this bounded timing comparison. Separate [regressions](../tests/test_revision.py) exercise holds and malformed inputs. Do not convert unknowns to clean results.
- `wall_ns` includes startup, local status retrieval, packaging and exit. `import_ns`, `check_ns` and `cpu_ns` are inner measurements. `peak_rss_bytes` is the process high-water mark on Linux, including the harness and interpreter, without subtracting a baseline. Other systems report null. `scratch_bytes` sums logical file sizes left by the checker. It excludes shared inputs, interpreter and transient peak workspace.
- `all_bytes` and `review_bytes` encode identical normalized decision fields for every method. The smaller set approximates a review queue. `raw_report_bytes` and `attention_bytes` measure richer API payloads with and without resolved items. They count compact UTF-8 JSON before a trailing newline. They do not measure model tokens. Timing and output differ by hardware and interpreter.
- `evaluations` counts actual side evaluations in the engine. A full pass still shares decoding and storage. An empty change set does not imply a free run. Reading, hashing and comparing sources still have costs. Full human review would inspect all marked lines. This benchmark does not show how long that takes or the benefit of skipping any line.

A generated [Quarto narrative](https://quarto.org/docs/computations/inline-code.html) can be the simplest option if regeneration is acceptable. A short script can be lighter for one stable export. [DocPull](https://github.com/raintree-technology/docpull) tracks web evidence and citation impact. [research-diff](https://github.com/simplifiedmachine/research-diff) connects research claims and evidence. [Doc Detective](https://docs.doc-detective.com/reference/docs-as-tests/overview) executes documented steps. These tools have different inputs and promises. This test does not assign scores to them. Evaluate actual adoption costs with the [field protocol](field-trial.md).
