# Licenses and dependency policy

The project code and original synthetic fixtures are offered under [Apache-2.0](LICENSE). It permits commercial integration, modification and redistribution under its conditions and includes an express patent grant from contributors. Preserve notices, mark changed files where required and review the full text. Data, trademarks and material outside this source distribution remain subject to their own rights. The code license gives no permission to reuse documents processed with the tool.

The package metadata records Apache-2.0 for the software together with OGL-UK-3.0 for the included UK example. The software can be used separately. The source archive also carries separate Unicode, PDDL and MIT material identified below. Preserve applicable notices when sharing any portion.

## Runtime

The wheel uses the [Python standard library](https://docs.python.org/3/license.html) and the SQLite library supplied by the Python installation. [SQLite](https://sqlite.org/copyright.html) is dedicated to the public domain. No database server, JavaScript framework, inference SDK, browser or downloaded model is included. Platform distributors may bundle libraries with additional terms.

## Example data

- The two [starter CSVs](reckonlint/starter/SOURCE.md), their rendered example in the README, the monthly replay and annual time series reproduce UK official statistics. Source: Office for National Statistics licensed under the Open Government Licence v.3.0. Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). © Crown copyright 2026. The bundled starter includes this attribution. The files are independent transcriptions or projections. We include no official logo or third-party graphics.
- The [annual data package and timing examples](examples/publishing/README.md) identify editions, transformations, and source and license links. The annual packaging is under PDDL 1.0, with the ONS terms preserved. The timing projection retains the [MIT license](examples/publishing/LICENSE-TURBOVEC.txt) from TurboVec. The examples do not imply endorsement.

The files in [examples/cldr](examples/cldr/) originate in [Unicode CLDR JSON](https://github.com/unicode-org/cldr-json) releases 45.0.0 and 47.0.0. Copyright © 2015-2024 Unicode, Inc. See [Unicode License V3](examples/cldr/LICENSE-UNICODE.txt). The display-name files are unmodified snapshots. The two population CSVs are reduced projections with renamed columns and added locators. The example documentation records upstream objects, changes and verification steps. Preserve the license with copies or substantial portions. No endorsement is implied.

The [Census example](examples/census/README.md) contains two 50-row projections of published U.S. Census Bureau statistical fields, Population Estimates Program, Vintage 2025 and Vintage 2026. See the [public-use statement](https://www.census.gov/about/policies/citation.html). Attribution refers only to the original observations. Selection, comparison, ranking and editorial exercises are independent. No original workbook, trademark or logo is included.

## Optional tools observed during development

These are separate tools. No third-party package binaries, browser builds or tokenizer dictionaries are redistributed here. Versions below identify the exercised interfaces, separate from the wheel's dependency list.

| Component | Version used | Purpose and license |
|---|---|---|
| [Docling Core](https://github.com/docling-project/docling-core) | 2.110.0 | Generate and validate the synthetic export, MIT |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | 1.29.0 | Optional local stdio example, MIT |
| [tiktoken](https://github.com/openai/tiktoken) | 0.14.0 | Optional offline token counter, MIT for the package. Obtain the encoding independently under applicable terms. |
| [DocPull](https://github.com/raintree-technology/docpull) | 6.12.0 | Optional local passage comparison, MIT |
| [research-diff](https://github.com/simplifiedmachine/research-diff) | 0.7.2 | Optional local metrics comparison, MIT |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | 4.26.0 | Optional local check of the editor schema, MIT |
| [Ruff](https://github.com/astral-sh/ruff) | 0.17.8 | Formatting and lint, MIT |
| [setuptools](https://github.com/pypa/setuptools), [wheel](https://github.com/pypa/wheel) | 84.2.1, 0.48.0 | Packaging, MIT |
| [Playwright](https://github.com/microsoft/playwright-python) | 1.62.0 | Browser checks during preparation, Apache-2.0. The separately obtained Chromium build is covered by its distribution terms. |
| [actions/checkout](https://github.com/actions/checkout), [actions/setup-python](https://github.com/actions/setup-python) | v6 commits in CI | Optional GitHub-hosted workflow, MIT |

### Optional imports for the comparison

The API-only environment used 13 distributions. DocPull and research-diff are listed above. The other MIT-licensed imports were system-diff 0.10.0, rich 15.0.0, markdown-it-py 4.4.0, mdurl 0.1.2, pydantic 2.13.4, pydantic-core 2.46.4, annotated-types 0.8.0, typing-inspection 0.4.3 and PyYAML 6.0.3. Pygments 2.21.0 uses BSD-2-Clause and typing-extensions 4.16.0 uses PSF-2.0. These are test inputs. They are not needed by the core, bundled, or a complete dependency set for either upstream application.

Keep optional integrations in separate environments. Check exact releases, transitive dependencies, current support and license notices before upgrading or redistributing any additional tool. A version pin records what was tested. It does not certify safety or continued upstream maintenance.
