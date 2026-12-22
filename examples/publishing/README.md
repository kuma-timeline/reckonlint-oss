# Three public-source replays

Run `python3 -IB examples/publishing/replay.py` in the source checkout. The command is offline. It returns 0 when the stated review counts reproduce, including the expected disagreements. Each example uses the shared plan evaluator and then rebuilds from its captured inputs. No upstream project has endorsed or adopted these checks.

## UK release dates

[11 September](https://www.ons.gov.uk/economy/grossdomesticproductgdp/bulletins/gdpmonthlyestimateuk/july2026), [15 October](https://www.ons.gov.uk/economy/grossdomesticproductgdp/bulletins/gdpmonthlyestimateuk/august2026) and [12 November 2026](https://www.ons.gov.uk/economy/grossdomesticproductgdp/bulletins/gdpmonthlyestimateuk/september2026) are **publication dates**. See sections 1 and 2. The following six manually transcribed figures become three independent checks.

| Observed period | Earlier value | Revised value | Releases |
|---|---:|---:|---|
| June, previous month | +0.3% | +0.4% | September and October |
| August, previous month | +0.1% | 0.0% | October and November |
| Three months through August, preceding three months | +0.7% | +0.6% | October and November |

All three change. Their periods and denominators differ. “No growth” uses 0.0 at the published precision. See the [starter](../../reckonlint/starter/SOURCE.md) for a separate test of current and historical language. None of these comparisons fetches current GDP.

## Annual data and rounded claims

The [datasets/gdp-uk snapshot](https://github.com/datasets/gdp-uk/tree/bdd1cc0e133934d1ab02863e0604bf5d61a6dfbf) packages annual real GDP. Its [refresh workflow](https://github.com/datasets/gdp-uk/blob/bdd1cc0e133934d1ab02863e0604bf5d61a6dfbf/.github/workflows/actions.yml) and [editorial change](https://github.com/datasets/gdp-uk/commit/bdd1cc0e133934d1ab02863e0604bf5d61a6dfbf) illustrate where a check can help. A CSV can pass a structural check while changing a rounded headline.

[annual.csv](annual.csv) preserves 78 annual rows with LF line endings. The [upstream CSV](https://github.com/datasets/gdp-uk/blob/bdd1cc0e133934d1ab02863e0604bf5d61a6dfbf/data/data.csv) has blob ID `f29c1c6add37eda9a676057028baf485cee7337a`. ABMI is a seasonally adjusted chained volume measure in £ millions. December 31 identifies a year. The two endpoint values are 468,350 in 1948 and 2,940,195 in 2025. Divide the latter by the former for about 6.28.

We test £2.9 trillion, £470 billion and 6.3 times in each of the README and package description, using a lower inclusive and upper exclusive boundary. This assumes half-up rounding of positive observations to £0.1 trillion, £10 billion and 0.1 times respectively. The year span adds two checks. The chart title adds a test that the latest value exceeds six times the 1948 value. This is our reading of the headline. There are **15 checks, zero alerts** at the pinned release. The separate test with an invented £2,950,000 million value crosses two upper bounds.

Try `python3 -IB examples/publishing/replay.py --annual-root /path/to/isolated/gdp-uk` after the existing CSV and structural checks, before generating or committing a page. Only the local `README.md`, `datapackage.json` and `data/data.csv` are read. Inspect the template and the rounding assumptions when the page changes. This companion does not validate original compilation methodology or replace schema checks.

## Benchmark ranges

An [issue](https://github.com/RyanCodrai/turbovec/issues/298) identified a stale range. A [later correction](https://github.com/RyanCodrai/turbovec/pull/327) had to account for a newer benchmark run. See the [actual text change](https://github.com/RyanCodrai/turbovec/commit/2d78e4909094addfc3a3c626ca0b8f03235d2564) and [eight speed files](https://github.com/RyanCodrai/turbovec/tree/2d78e4909094addfc3a3c626ca0b8f03235d2564/benchmarks/results).

[timings.csv](timings.csv) transcribes the measured millisecond fields, filenames and Git blob IDs. We recompute `100 × (faiss_ms_per_query / tq_ms_per_query − 1)` exactly and round to the nearest whole percent. A halfway value stops the adapter for a policy decision. The eight combinations comprise 1,536 and 3,072 dimensions, 2 and 4 bits, and two thread settings. The smallest and largest derived values are about 19.417% and 31.059%.

| Recorded wording | Expected endpoint alerts against the same eight cells |
|---|---:|
| Prior ranges of 10–19% and 16–24% at lines 19 and 155 | 4 |
| Corrected 19–31% at both locations | 0 |

This replays the documented text correction under a **single** data vintage. We did not measure hardware speed, use issue figures as ground truth or imply an open bug. The two range endpoints are checked by the engine's `min` and `max` operations.

Try `python3 -IB examples/publishing/replay.py --arm-root /path/to/isolated/turbovec` after generating benchmark data and before updating a README. The adapter reads the eight specified files and recognizes two specific lines in the cited Markdown template. Adapt it when the workload, baseline, machine, columns or captions change. It cannot judge that a benchmark was run recently enough.

For both local adapters, pass an authorized, stable, isolated export. No upstream code is run. Exit 0 means agreement, 1 means review, 2 means unknown and 3 means unexpected input or template. For another pipeline, use the projection and binding pattern, replace the selectors and compare against hand-checked examples. The helper expects small files that fit memory.

## Data credit

Source: Office for National Statistics licensed under the Open Government Licence v.3.0. Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). © Crown copyright 2026. See [ONS terms](https://www.ons.gov.uk/help/terms-conditions) and the [ABMI series](https://www.ons.gov.uk/economy/grossdomesticproductgdp/timeseries/abmi/qna). [datasets/gdp-uk](https://github.com/datasets/gdp-uk/blob/bdd1cc0e133934d1ab02863e0604bf5d61a6dfbf/README.md) dedicates its packaging under [PDDL 1.0](https://opendatacommons.org/licenses/pddl/1-0/). The [TurboVec license](LICENSE-TURBOVEC.txt) accompanies the timing projection. All projections, checks, derived summaries and interpretations here are independent.
