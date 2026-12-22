# Replaying a change in Unicode CLDR

The supplied files cover two past releases. They do not describe current populations or legal boundaries. [Unicode License V3](LICENSE-UNICODE.txt) covers the upstream data and these projections. Unicode, Inc. has not endorsed this project.

## Positions in a 258-entry table

Run `python3 -m reckonlint check examples/cldr/population.json --work .reckonlint-cldr --html population.html` from the checkout. The expected exit is 1. Open the RE claim. The quoted amount survives. BT and GY both overtake it.

The CSVs include every key under `/supplemental/territoryInfo` with the original `_population` value and pointer. They omit the other fields. See [file URLs and object digests](population-sources.json) and [projection code](population.py). To audit the conversion from local copies, run `python3 examples/cldr/population.py territoryInfo-45.json territoryInfo-47.json`. No download occurs.

The test independently counts larger values using sorted observations in each edition. RE stays at 787,584 and moves from 165 to 167. EH stays at 652,271 and moves from 169 to 170. JP drops from 125,507,000 to 123,202,000 and crosses the 124,000,000 cutoff while remaining 11th. Of 258 literal keys, 229 values differ. Four out of eight registered claims change.

## A hand-edited position

Try [the marked Markdown file](brief.md) with the [rank workflow](../../docs/rank.md). The release dates in [the registry](reckonlint.toml) come from the [CLDR 45](https://cldr.unicode.org/downloads/cldr-45) and [CLDR 47](https://cldr.unicode.org/downloads/cldr-47) releases. They identify these historical versions. They do not date the underlying population estimates.

## Display labels in three languages

Run `python3 -m reckonlint check examples/cldr/plan.json --work .reckonlint-names`. The six JSON files are unmodified Git blobs listed in [sources.json](sources.json). The comparison uses the named entries including alternative keys, without CLDR fallback resolution. English changes from 315 to 316 entries, Japanese from 311 to 310 and Chinese from 310 to 303. There are 11 changed keys. Six of nine declared assertions change. The JP labels are unchanged.

All 17 real-data claims are tested against the source projections in `tests/test_population.py` and `tests/test_real.py`. These tests establish behavior on the selected releases and rules only. The source rights decision applies to the examples, never to unrelated user data.
