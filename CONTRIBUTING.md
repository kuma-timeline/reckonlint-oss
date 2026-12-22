# Contributing

A useful report starts with a missed update or a needless check. Please explain what the earlier statement meant, which source changed and how you established the expected result. A two-row fictional example is often enough. For a sensitive concern follow [SECURITY.md](SECURITY.md).

## Development loop

```sh
python3 -B -m unittest discover -v
python3 -B examples/check_readme.py
python3 -B benchmarks/boundary.py
python3 -B benchmarks/compare.py
python3 -B benchmarks/scale.py ./local/trial --documents 200 --distribution spread
```

Use a new benchmark directory. A full stress run consumes much more space. For optional style checks use Ruff 0.17.8 with `ruff check .` and `ruff format --check .`. See [the test plan](docs/evaluation.md). Keep the ordinary test suite offline, deterministic and free of runtime installation steps.

Run `python3 -B scripts/source_guard.py` on a clean checkout or a fresh full source ZIP before generating local data. Review paths in `release-files.txt` explicitly when adding files. A packaged ZIP also includes `SHA256SUMS`. The guard rejects stray outputs, symbolic links, unreviewed paths and some credential patterns. Review allowed content and file history by hand too. A build backend adds packaging metadata to a Python sdist and excludes repository files. Use the full source distribution ZIP for this particular check.

- Include paired evidence, a hand calculation, a case that should remain clean and a case that must remain uncertain. Cover a restart where relevant.
- Verify that a sparse update and a full snapshot agree on the normalized result, reasons and supporting hashes. Avoid hiding ambiguous cases in averages.
- For converter interoperability give the exact version, tested subset, loss of information, upstream links and minimal reproduction. Search current issues and proposed fixes first. Keep upstream-specific logic outside the evaluator where possible.
- Never submit application ledgers, credentials, personal data, business dictionaries, copyrighted source documents without permission or production logs. Include ownership or compatible license information for every fixture.
- By submitting work you represent that you are authorized to contribute it under Apache-2.0, except for separately identified materials with compatible redistribution terms.

## Maintenance policy

Correctness, privacy and recoverability come before throughput. Prioritize a reproducible false clean result or data disclosure, then loss of provenance or restart faults, then integration and performance. Triage by affected operation, ambiguity, platform and reproduction quality. No availability or response-time commitment is implied.

Run `python3 -B benchmarks/audit.py` against the exact measured source when verifying release evidence. It reads the retained logs and checks component digests. Development changes to an engine component can invalidate that identity. Refresh measurements for release, preserving older results under their original version. Ordinary pull requests use small live tests.

Before tagging a release, validate installation from a clean source archive and a local wheel. Replay the known labels, property tests and a representative large run. Review generated artifacts, rights and version changes. Record important outcomes and regressions in the changelog. An incompatible journal change needs an explicit migration or a documented replay from retained sources. Never overwrite an older workspace in place.

A manageable maintenance schedule is a weekly issue review and a monthly dependency and example check, adjusted for volume and urgency. Request execution reports from real maintainers using public or synthetic cases. Record documented third-party integrations, failures, fixes and repeat runs only with consent. The tool sends no usage telemetry.

## Rebuild a candidate

Use a clean, trusted source ZIP with the included release manifest, Python 3.12.16, setuptools 84.2.1 and wheel 0.48.0 for the reference build. Use an isolated environment with these tools already installed. Keep all outputs outside the checkout.

```sh
python3 -IB scripts/build_release.py . ../rebuilt
python3 -IB scripts/sbom.py ../rebuilt > ../inventory.spdx.json
```

The first script builds twice in disposable directories, checks the manifest, sdist, wheel metadata and RECORD hashes, and requires matching bytes. It refuses an existing output directory. It does not sign, push or upload. Different Python or compression versions may change digests. The inventory describes package-level artifacts, included example data and host requirements. Use `--created` with the original UTC timestamp to repeat a given inventory. Build tools, CI action revisions and optional adapters are documented separately in `THIRD_PARTY.md`.
