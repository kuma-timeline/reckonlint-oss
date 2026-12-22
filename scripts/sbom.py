"""Emit a package-level SPDX 2.3 inventory of a local release. Stdlib only."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import tomllib
from datetime import datetime, timezone
from email import message_from_bytes
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def inventory(folder, created):
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", created):
        raise ValueError("use a UTC time in whole seconds")
    datetime.fromisoformat(created)
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = metadata["version"]
    base = f"reckonlint-{version}"
    packages = []
    links = []

    def add(tag, name, license="NOASSERTION", location="NOASSERTION", **kw):
        packages.append(
            dict(
                SPDXID="SPDXRef-" + tag,
                name=name,
                filesAnalyzed=False,
                downloadLocation=location,
                licenseDeclared=license,
                licenseConcluded="NOASSERTION",
                copyrightText="NOASSERTION",
                **kw,
            )
        )

    def edge(subject, kind, obj):
        links.append(
            dict(
                spdxElementId="SPDXRef-" + subject,
                relationshipType=kind,
                relatedSpdxElement="SPDXRef-" + obj,
            )
        )

    for variant, ext in (
        ("Wheel", "-py3-none-any.whl"),
        ("Source", "-source.zip"),
        ("Sdist", ".tar.gz"),
    ):
        path = folder / (base + ext)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"missing regular release artifact {path.name}")
        with path.open("rb") as f:
            checksum = hashlib.file_digest(f, "sha256").hexdigest()
        if variant == "Wheel":
            with ZipFile(path) as z:
                m = message_from_bytes(z.read(base + ".dist-info/METADATA"))
                if (
                    m["Name"] != "reckonlint"
                    or m["Version"] != version
                    or m["License-Expression"] != metadata["license"]
                    or m.get_all("Requires-Dist")
                ):
                    raise ValueError("unexpected wheel metadata or runtime dependencies")
        add(
            variant,
            "reckonlint",
            metadata["license"],
            versionInfo=version,
            packageFileName=path.name,
            checksums=[dict(algorithm="SHA256", checksumValue=checksum)],
            comment="Original code Apache-2.0. Check contained data licenses separately.",
        )
        edge("DOCUMENT", "DESCRIBES", variant)
        edge(variant, "CONTAINS", "ONS")
        if variant != "Wheel":
            for other in ("CLDR", "Annual", "Timings", "Census"):
                edge(variant, "CONTAINS", other)
    add(
        "Python",
        "Python",
        "PSF-2.0",
        versionInfo=metadata["requires-python"],
        comment="Provided by the user. Exact runtime and system libraries depend on the host.",
    )
    add("SQLite", "SQLite", comment="Public domain. Host library with JSON support.")
    for runtime in ("Python", "SQLite"):
        edge("Wheel", "DEPENDS_ON", runtime)
    add(
        "ONS",
        "Office for National Statistics monthly GDP observations",
        "OGL-UK-3.0",
        versionInfo="2026 UK releases",
        comment="Manual projections. See reckonlint/starter/SOURCE.md.",
    )
    add(
        "CLDR",
        "Unicode CLDR snapshots and projections",
        "Unicode-3.0",
        versionInfo="45 and 47",
        comment="See examples/cldr/README.md.",
    )
    add(
        "Census",
        "U.S. Census Bureau state estimate projections",
        location="https://www.census.gov/data/tables/time-series/demo/popest/2020s-state-total.html",
        versionInfo="Vintage 2025 and Vintage 2026",
        comment="Published federal data. See examples/census/README.md for credit, dates, fields and public use.",
    )
    add(
        "Annual",
        "UK GDP annual series and packaging",
        "OGL-UK-3.0 AND PDDL-1.0",
        "https://github.com/datasets/gdp-uk/tree/bdd1cc0e133934d1ab02863e0604bf5d61a6dfbf",
    )
    add(
        "Timings",
        "TurboVec timing projection",
        "MIT",
        "https://github.com/RyanCodrai/turbovec/tree/2d78e4909094addfc3a3c626ca0b8f03235d2564",
    )
    for tool, number in [("setuptools", "84.2.1"), ("wheel", "0.48.0")]:
        add("build-" + tool, tool, "MIT", versionInfo=number, comment="Build reference only.")
        edge("build-" + tool, "BUILD_DEPENDENCY_OF", "Wheel")
    key = hashlib.sha256(json.dumps([packages, links, created], sort_keys=True).encode()).hexdigest()
    return {
        "spdxVersion": "SPDX-2.3",
        "SPDXID": "SPDXRef-DOCUMENT",
        "dataLicense": "CC0-1.0",
        "name": base,
        "documentNamespace": "urn:sha256:" + key,
        "creationInfo": {"created": created, "creators": ["Tool: ReckonLint-inventory-" + version]},
        "comment": "Package-level release inventory. Host libraries and optional development environments require their own audit.",
        "packages": packages,
        "relationships": links,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--created", default=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    args = parser.parse_args()
    print(json.dumps(inventory(args.folder, args.created), indent=2, sort_keys=True))
