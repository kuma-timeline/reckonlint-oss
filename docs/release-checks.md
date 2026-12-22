# Checks for 0.1.0rc2

## Published examples

The [three-marker exercise](../reckonlint/starter/SOURCE.md) is based on an observed revision. The publication text was written for the exercise. The unmodified raw plan evaluator finds one changed result. It needs a person to distinguish a current estimate from a dated quotation. The [other replays](../examples/publishing/README.md) use public observations, explicit date ranges, arithmetic and declared rounding assumptions. The adapters do not read prose for meaning.

## Exhaustive small comparison

Run `python3 -IB benchmarks/grid.py`. Compare counts with [one recorded run](../benchmarks/results/grid-rc2.json). Time and disk usage vary.

- Form every old and new pair of two integer values from {0, 1, 2}. Cross those 81 pairs with change or no change in an unrelated cell and change or no change in an applicable footnote. Retain all 324 combinations, including no-ops, ties and offsetting edits.
- For each pair, check A, the sum of A and B, whether the sum is at least two, and A's descending competition rank including tie count. Each case has the same membership. A changed applicable footnote always warrants inspection. Otherwise inspect a changed answer. The independent reference uses direct integer arithmetic.
- All baselines get the right scope and the note. One hashes the complete three-cell input for that case. The scoped variant omits irrelevant cells. Both use SHA-256 of an ordered representation. The specialized implementation also recalculates the relevant expression if its scoped input changes. The two ReckonLint modes run all 1,296 assertions and compare the old and new results and state against the reference.

| Method | Needs review, caught | Misses | Unnecessary flags | Correct clean decisions |
|---|---:|---:|---:|---:|
| Whole input hash | 1,060 | 0 | 200 | 36 |
| Scoped hash | 1,060 | 0 | 128 | 108 |
| Scoped hash with four dedicated formulas | 1,060 | 0 | 0 | 236 |
| Full evaluation | 1,060 | 0 | 0 | 236 |
| Incremental evaluation | 1,060 | 0 | 0 | 236 |

For direct literal checks, the scoped hash also made zero mistakes. Its 128 extra flags came from unchanged sums (20), threshold answers (72) and ranks (36). The specialized calculation matched the engine and used far less time for this in-memory task. It does not build a durable journal. The recorded incremental run reused only 108 after-side results. Full execution was faster in this high-change case. Timing across rows is **not a speed ranking**. The in-memory baselines and the persisted evaluations do different amounts of work.

This grid removes selection within a deliberately narrow space. It cannot estimate field accuracy. It says nothing about prevalence, missing declarations, discovery of dependencies, real editorial effort, adoption or model usage. The [earlier evaluation](evaluation.md) includes examples where scoped hashes are sufficient as well as known pitfalls. Use the [field protocol](field-trial.md) for consequences on a real workload.

## Recheck

```sh
python3 -B scripts/source_guard.py
python3 -B -m unittest discover -v
python3 -IB examples/publishing/replay.py
python3 -IB benchmarks/grid.py
python3 -B examples/check_readme.py
```

Run the source guard on the clean release tree, before creating local files. From a clean directory, also try the [isolated installation check](brief.md#scripted-installation-check). It creates a new environment and reports machine time. A human reading, choosing keys and approving coverage is a separate measurement.
