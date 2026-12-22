# ReckonLint

**A dataset changed. Which lines of your article need review?**

Keep a current estimate and its historical quotation in the same Markdown file. Check both against dated CSVs, offline. In pull requests, flag the line that needs an edit and catch lost registrations. For ranks and formulas, trace a change back to the rows or conditions that caused it.

Python 3.11+ with SQLite JSON support. No runtime packages, models, account or server. [日本語](docs/ja.md) · [Use your own data](#use-your-own-data) · [Set up a pull request check](examples/ci/README.md)

## Try two updates with one command

Run from the extracted source folder. Choose a directory that does not exist.

```sh
python3 -B -m reckonlint trial walkthrough --text
```

```text
Two updates. Three marked claims per run.
01-stale      historical  REVIEW  brief.md:3  expected 0.0%
02-fixed      historical  PASS
03-revision   simulation  REVIEW  brief.md:5  expected 0.5%
04-repaired   simulation  PASS
Keep the October quotation on line 4. The second update is simulated.
Open README.md in the new directory to repeat each check.
```

The first update uses **a real UK GDP revision**. The second deliberately changes July to exercise the next edit. The trial checks the expected decisions and returns 0 if all four reproduce. It creates only teaching files. It never edits your repository.

| Practice article | Old text | Evidence for that sentence | First check |
|---|---:|---:|---|
| Line 3 · August, updated estimate | +0.1% | 0.0% | Review |
| Line 4 · August, as reported in October | +0.1% | +0.1% | Keep |
| Line 5 · July, updated estimate | +0.4% | +0.4% | Keep |

Open `walkthrough/01-stale.md`. To repeat that PR check, run the commands separately. Expect exit 1 on the first and 0 on the second. `--public` works here because this practice dataset explicitly approves each location. Omit the flag for counts only.

```sh
python3 -B -m reckonlint pr walkthrough/00-base walkthrough/01-stale --public
python3 -B -m reckonlint pr walkthrough/00-base walkthrough/02-fixed --public
```

## Test the opposite cases

| Hand-edited article | Amount | Rank | Line to revisit |
|---|---|---|---|
| [CLDR field RE](examples/cldr/brief.md) | Unchanged | 165 → 167 | 3, current rank |
| [New York estimate](examples/census/brief.md) | 20002427 → 19947809 | Unchanged at 4 | 3, current count |

Run separately from the source folder. Both sample articles contain one deliberate stale mark and return 1. Both keep their dated quote on line 4. Use new local work directories.

```sh
python3 -B -m reckonlint brief examples/cldr --work cldr-audit --text
python3 -B -m reckonlint brief examples/census --work state-audit --attention
```

The [rank guide](docs/rank.md) covers ties, row counts and repairs. The [paired comparison](docs/paired.md) also includes a small dedicated script for fixed exports. `--attention` is private JSON with all unresolved items. Use the default counts-only PR mode for shared logs.

## Make the edit yourself

In October 2026 the UK Office for National Statistics reported August monthly real GDP growth of **+0.1%**. In November it revised August to **0.0%**. July stayed at **+0.4%**. A practice article mentions those figures in three places.

From a fresh source checkout or extracted source ZIP, run these two commands. No package installation is needed.

```sh
python3 -B -m reckonlint init news
python3 -B -m reckonlint brief news --text --html review.html
```

**Expect exit 1.** Open `review.html`. Line 3 still presents the old number as current. Line 4 correctly quotes the October release. Line 5 needs no edit.

![The offline article check flags August's updated estimate. It leaves the quotation from 15 October and the July figure alone.](docs/ons.png)

Edit **only line 3** of `news/brief.md`, changing `+0.1%` to `0.0%` between the comments. Keep the historical quote. Run the next command.

```sh
python3 -B -m reckonlint brief news --text
```

Expect exit **0** and one `matches_update`. The original revision remains visible. Add `--strict` to require review of that change even after an exact edit. Reports never overwrite files, so use a new name for the next HTML export.

Source: Office for National Statistics licensed under the Open Government Licence v.3.0. [Bulletins, attribution and transcription](reckonlint/starter/SOURCE.md). This is a historical replay of two releases. “Latest” means the second supplied edition. There is no live lookup.

## Use your own data

Surround an exact decimal in your Markdown source with a named pair of comments.

```md
August growth was <!--rl:aug-->+0.1%<!--/rl-->.
```

Given `brief.md` and `series.csv` with `id,value`, the following command drafts a new file in the current directory.

```sh
reckonlint draft series.csv --article brief.md --date 2026-11-12 --percent --out reckonlint.toml
```

The draft assumes the marker name equals the row ID. Adjust where necessary. Bind `aug` to `2026-08`, for example.

```toml
[claims]
aug = { row = "2026-08", edition = "latest" }
```

Review the keys, time bindings, units, conditions, rights and coverage. Until then the draft stays on hold. When an edition changes, add its stanza with `reckonlint draft next.csv --date 2026-12-11` and move the two comparison dates. Run `reckonlint brief` for JSON or `reckonlint brief --text` for line numbers. [Complete walkthrough](docs/brief.md) · [GitHub Actions example](examples/ci/README.md)

A person decides what a sentence means and which conditions it relies on. ReckonLint checks explicitly registered facts. It cannot recognize a missing qualification in surrounding prose or verify a publisher’s claim of completeness.

## Check the next pull request

Use `reckonlint pr BASE HEAD` with two stable exports. Counts are the default. Get a job summary, and optionally show only explicitly approved locations or evidence values. Use `reckonlint advance --out proposed.toml` for one pre-reviewed new edition. No proposal can silently approve its own data. Removing a registration or substituting a pinned input blocks the check.

| Result | Meaning |
|---|---|
| 0 · Pass | All registered checks passed |
| 1 · Review | Investigate an article or calculation |
| 2 · Hold | Evidence, coverage, approval or resources need attention |
| 3 · Error | Check the inputs, file integrity or runtime |

The [read-only GitHub Actions example](examples/ci/README.md) runs on all PRs. It requires a trusted base and prior review of new release metadata. Start advisory. Protect workflow changes separately. [Pilot it on two real updates](docs/field-trial.md#two-update-adoption-log).

## Install a local wheel

Use the source commands above, or verify a release wheel against its trusted SHA-256 and install it in a fresh virtual environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --no-deps ./reckonlint-0.1.0rc4-py3-none-any.whl
reckonlint doctor
```

The wheel includes `trial`, `pr`, `advance`, `init`, `draft`, `brief`, the full plan engine and an offline demo. The remaining examples, tests and benchmarks ship in the source archive. [Installation and trial measurements](docs/brief.md#scripted-installation-check)

## Go beyond quoted numbers

| When you maintain… | Try this |
|---|---|
| A report and its data package | [Check two summaries, a chart and year coverage](examples/publishing/README.md) against 78 annual UK observations, with explicit rounding |
| A benchmark README | [Replay a documented correction](examples/publishing/README.md#benchmark-ranges) from eight published timings |
| A table with footnotes | [Change just one protocol](examples/first-csv/README.md) and follow the affected claims to three locations |
| A multilingual release | [Recheck a ranking](examples/cldr/README.md) and names in three languages |

A real example from Unicode CLDR 45 and 47 illustrates the problem. The value recorded for **Réunion (RE) stayed at 787,584**. Its position among the **258 literal entries** went from **165 to 167**. Two other records crossed it.

| Code | Edition 45 | Edition 47 | Consequence for RE |
|---|---:|---:|---|
| RE (Réunion) | 787,584 | 787,584 | Quoted value remains valid |
| BT (Bhutan) | 782,318 | 884,546 | Moved above RE |
| GY (Guyana) | 750,204 | 794,099 | Moved above RE |

The [Unicode example](examples/cldr/README.md) ranks fields in these files. The releases include special territory codes and estimates with different reference dates. Use a suitable demographic source for present-day comparisons.

From this checkout run `python3 -B examples/check_readme.py`. It verifies 12 numbers in that paragraph and table. In a separate copy change the opening rank of 167 to 168 and run `python3 -B examples/check_readme.py --article /path/to/copy.md`. The binding recognizes only this specific template.

For the full plan API, try a fictional team ranking and a changed footnote.

```sh
python3 -B -m reckonlint demo --work .reckonlint-demo --copy-plan sample.json --html example.html
```

Three of five assertions need attention. The exercise returns success if the expected pattern appears. Change `sample.json` to test your own selection and run `python3 -B -m reckonlint check sample.json --work .reckonlint`. [Plan reference](docs/contract.md) · [Generate plans from typed data](examples/emit.py) · [Docling subset](examples/docling/README.md)

```python
import reckonlint as rl

report = rl.run("sample.json", ".reckonlint")
if report["current"] and report["phase"] == "done":
    for edge in rl.impact(".reckonlint", report["job"]):
        print(edge["output"], edge["claim"], edge["state"])
```

A plan can require a named row, a supporting clause, a selected population or a calculation. The engine evaluates exact values, totals, counts, rankings with ties, ratios, thresholds, absence, minimum, maximum and mean. A fixed list of IDs freezes the candidates. Use a predicate when new entrants matter.

## Decide whether it fits

A scoped hash is often enough for a literal. A small custom script can be faster for one formula. ReckonLint is useful when multiple outputs depend on overlapping sets, conditions or editions and you need a review trail. [Comparison and limits](docs/evaluation.md) · [Collection and verification costs](docs/scale.md)

Only the declared evidence is checked. The tool cannot prove facts against the world, infer missing rules, enforce rights or approve publication. Keep private ledgers, raw data and HTML out of source control. Treat text from sources as untrusted data.

[Recovery and API](docs/operations.md) · [Trial protocol](docs/field-trial.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Licenses](THIRD_PARTY.md)

Release candidate 0.1.0rc4. Code is licensed under [Apache-2.0](LICENSE). Example datasets carry separate terms. Run `python3 -B -m unittest discover -v` for the offline suite.
