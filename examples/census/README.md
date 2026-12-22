# Same day, two estimates, one position

New York's estimated resident population on **July 1, 2025** changed from **20,002,427** in Vintage 2025 to **19,947,809** in Vintage 2026. The difference is −54,618. A statement that it reached 20 million needs review. Its position among the 50 states stayed fourth.

Run from the extracted source directory, with a new output path. The sample article deliberately prints the old estimate on line 3. Expect exit 1.

```sh
python3 -B -m reckonlint brief examples/census --work census-review --text --html census.html
```

| Line | Meaning | Decision |
|---|---|---|
| 3 | Current estimate in the supplied releases | Replace `20002427` with `19947809` after review |
| 4 | What Vintage 2025 said | Keep `20002427` |
| 5 | Rank in the latest supplied table | Keep `4` |

Work on a copy. Change only line 3 and rerun without `--html`. Expect exit 0. Try `--strict` to retain the underlying change as a review. The practice prose is original. This test says nothing about changes between the populations of 2025 and 2026. The threshold statement above is separately tested as a Boolean in [the regression suite](../../tests/test_revision.py). The three registered marks cover only those three literals.

## Sources and rights

Source: U.S. Census Bureau, Population Estimates Program. [State Population Totals and Components of Change](https://www.census.gov/data/tables/time-series/demo/popest/2020s-state-total.html), annual totals and rates, accessed 22 December 2026. These are published government statistical fields. See the [public-use and attribution statement](https://www.census.gov/about/policies/citation.html) and [17 USC §105](https://uscode.house.gov/us/usc/t17/s105/). The Census Bureau is the source of the observations. We selected the rows, compared vintages and computed the positions and threshold. It has not reviewed or endorsed those computations.

| Release | Original, less than 1 MB each | Included projection |
|---|---|---|
| [27 January 2026](https://www.census.gov/newsroom/press-kits/2026/national-state-population-estimates.html) | [Vintage 2025](https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/state/totals/NST-EST2025-ALLDATA.csv) | [v2025.csv](v2025.csv) |
| [17 December 2026](https://www.census.gov/newsroom/press-kits/2026/vintage-2026-national-state-pop-estimates.html) | [Vintage 2026](https://www2.census.gov/programs-surveys/popest/datasets/2020-2026/state/totals/NST-EST2026-ALLDATA.csv) | [v2026.csv](v2026.csv) |

Both use `SUMLEV=040`, the 50 state FIPS identifiers, and **POPESTIMATE2025**. New York is `STATE=36`. Exclude DC, Puerto Rico and all aggregates. California, Texas and Florida exceed New York in each array. No other state ties it. Retaining all 50 observations makes the rank reproducible. The [registry](reckonlint.toml) records both original and projection digests.

Optional cross-check after obtaining both official CSVs independently, under the filenames linked above, in a local folder. No network code is used.

```sh
python3 -IB examples/census/projection.py /path/to/vintages
python3 -B -m unittest tests.test_revision.Table.test_census_value_crossing_with_stable_rank
```

Later downloads may change. Investigate digest mismatches before assigning a new revision. Never replace bytes behind a historical registration.
