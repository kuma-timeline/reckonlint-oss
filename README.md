# ReckonLint

**Catch stale numbers and rankings in Markdown when your CSV changes.** Mark the numbers you maintain. ReckonLint checks them offline and shows which lines need an edit.

[**Download source ZIP (0.1.0rc4, pre-release)**](https://github.com/kuma-timeline/reckonlint-oss/releases/download/v0.1.0rc4/reckonlint-0.1.0rc4-source.zip) · [View the sample report](docs/ons.png) · [Release notes & checksums](https://github.com/kuma-timeline/reckonlint-oss/releases/tag/v0.1.0rc4) · [日本語](docs/ja.md)

**Same number, two lines, one edit.** The UK Office for National Statistics revised its estimate of monthly GDP growth for August 2026. Our practice article uses [two real ONS releases](reckonlint/starter/SOURCE.md).

| Line in [brief.md](reckonlint/starter/brief.md) | Result |
|---|---|
| 3 · August, revised | **Review** +0.1% → 0.0% |
| 4 · August, 15 October quote | Keep +0.1% |
| 5 · July, unchanged | Keep +0.4% |

## Try two updates with one command

Extract the [source ZIP](https://github.com/kuma-timeline/reckonlint-oss/releases/download/v0.1.0rc4/reckonlint-0.1.0rc4-source.zip). Open a terminal in the folder containing `pyproject.toml`. Use Python 3.11+ with SQLite JSON support. No package installation, account or network access is needed after download.

```sh
python3 -B -m reckonlint trial ../reckonlint-trial --text
```

On Windows, use `py -3` in place of `python3`. Choose another output path if `../reckonlint-trial` exists, and use it in the commands below.

```text
01-stale      historical  REVIEW  brief.md:3  expected 0.0%
02-fixed      historical  PASS
03-revision   simulation  REVIEW  brief.md:5  expected 0.5%
04-repaired   simulation  PASS
```

The trial creates a new folder next to the source directory. The first pair replays the ONS correction. The second uses a fictional July revision. Exit 0 means all four decisions matched expectations. Open `../reckonlint-trial/01-stale.md` and compare the articles in `01-stale` and `02-fixed`. Only the number on line 3 needs changing.

[Stuck on the first run?](https://github.com/kuma-timeline/reckonlint-oss/issues/new?template=first-run.md) · [Install the offline wheel](#install-a-local-wheel)

## What do you maintain?

| Your work | Start here |
|---|---|
| Benchmark README | [Recheck two performance ranges against eight timings](examples/publishing/README.md#benchmark-ranges) using a documented TurboVec correction. |
| Data package | [Check rounded summaries and year coverage](examples/publishing/README.md#annual-data-and-rounded-claims) across a README and package metadata. |
| Report or article | [Mark a number and pin a quotation](#use-your-own-data). [Inspect a footnote change](examples/first-csv/README.md) even when the value stays fixed. |
| Pull requests | [Try a local check](examples/ci/README.md#see-the-decision-first) before adding the [read-only GitHub Actions workflow](examples/ci/README.md#stage-a-reviewed-wheel). |

From the source folder, run `python3 -IB examples/publishing/replay.py` to replay the benchmark and data package checks. See the [historical data and corrections](examples/publishing/README.md).

## Use your own data

Start with one current estimate and one dated quotation. In the [sample article](reckonlint/starter/brief.md), the two mentions have distinct markers.

```md
The updated estimate for August 2026 is <!--rl:aug-->+0.1%<!--/rl--> month on month.
On 15 October, the first estimate for August was <!--rl:first-->+0.1%<!--/rl-->.
```

Both markers point to the same row. The [sample configuration](reckonlint/starter/reckonlint.toml) gives each its own edition. Here are the rules without their display labels.

```toml
[claims]
aug   = { row = "2026-08", edition = "latest" }
first = { row = "2026-08", edition = "2026-10-15" }
```

`latest` means the newer supplied edition. You choose the source, row, dates, units, exceptions and coverage. ReckonLint checks registered claims only. Unmarked prose and the accuracy of the source itself remain yours to review.

1. [Make a first draft](docs/brief.md#first-check-with-your-own-data) from your CSV. A draft stays on hold until you review permissions and coverage.
2. [Add the next release](docs/brief.md#next-release) and keep the original CSV for dated quotes.
3. Inspect flagged lines, edit the article and rerun. An exact correction can return `matches_update`. Use `--strict` to require review of the underlying change too.

## Check the next pull request

Compare a trusted base and a proposed update. Try these separately after the trial. Expect exit 1, then 0.

```sh
python3 -B -m reckonlint pr ../reckonlint-trial/00-base ../reckonlint-trial/01-stale
python3 -B -m reckonlint pr ../reckonlint-trial/00-base ../reckonlint-trial/02-fixed
```

Shared logs default to counts and reasons. For public data, [opt in on the trusted base](examples/ci/README.md#choose-exactly-what-a-reviewer-may-see) to show approved line numbers and values. Keep local reports private.

| Exit | Next step |
|---|---|
| 0 · Pass | Registered checks passed. |
| 1 · Review | Inspect the affected article or calculation. |
| 2 · Hold | Resolve missing evidence, coverage, approval or resources. |
| 3 · Error | Check inputs, integrity or the runtime. |

Start with an advisory check. Advancing a release in CI requires [separate approval on the trusted base](examples/ci/README.md#next-month). A PR cannot approve its own CSV. If that step doesn't fit your workflow, use the local article check.

## A rank can change while the value stays fixed

A real example from Unicode CLDR 45 and 47 illustrates the problem. The value recorded for **Réunion (RE) stayed at 787,584**. Its position among the **258 literal entries** went from **165 to 167**. Two other records crossed it.

| Code | Edition 45 | Edition 47 | Consequence for RE |
|---|---:|---:|---|
| RE (Réunion) | 787,584 | 787,584 | Quoted value remains valid |
| BT (Bhutan) | 782,318 | 884,546 | Moved above RE |
| GY (Guyana) | 750,204 | 794,099 | Moved above RE |

The [Unicode example](examples/cldr/README.md) ranks fields in these files. The releases include special territory codes and estimates with different reference dates. Use a suitable demographic source for present-day comparisons.

**This README tests its own figures.** Run `python3 -B examples/check_readme.py` to check 12 assertions in the paragraph and table above. The [binding](examples/check_readme.py) targets this exact format. To see a failure, change 167 to 168 in a separate copy and run `python3 -B examples/check_readme.py --article ../copy.md`.

Compare the [rank example](docs/rank.md) with the [New York estimate](examples/census/README.md), where the value changed and the rank stayed fourth.

## Install a local wheel

For repeated use, download the [rc4 release kit](https://github.com/kuma-timeline/reckonlint-oss/releases/tag/v0.1.0rc4), verify its SHA-256 and extract it. In the kit folder containing `START-HERE.md`, run the following on macOS or Linux with a new virtual environment.

```sh
python3 -IB verify.py
python3 -m venv ../rl-env
. ../rl-env/bin/activate
python -m pip install --no-index --no-deps ./release/reckonlint-0.1.0rc4-py3-none-any.whl
reckonlint doctor
```

On Windows, use `py -3` for the first two lines. Skip activation and use `..\rl-env\Scripts\python.exe` for the pip command and `..\rl-env\Scripts\reckonlint.exe doctor` for the last line.

For your own data, run the installed CLI from a separate folder. The source ZIP includes the extra examples, tests and benchmarks.

## When to use ReckonLint

A short script may be simpler for one fixed formula. ReckonLint is useful when hand-edited outputs share evidence, depend on different editions or need a review trail. [Compare approaches](docs/paired.md) · [Earlier version-specific evaluations](docs/evaluation.md)

For calculations, [full plans](docs/contract.md) support totals, means, ratios, thresholds, rankings with ties and absence checks. [Generate a plan](examples/emit.py) · [Docling subset](examples/docling/README.md) · [Python API and recovery](docs/operations.md)

[Try two real updates](docs/field-trial.md#two-update-adoption-log) · [Share what worked or got in the way](https://github.com/kuma-timeline/reckonlint-oss/issues/new?template=integration.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

Release candidate 0.1.0rc4 · [Apache-2.0 code](LICENSE) · [Example data and notices](THIRD_PARTY.md) · UK data © Crown copyright, [Open Government Licence v3.0](reckonlint/starter/SOURCE.md)
