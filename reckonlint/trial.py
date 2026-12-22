"""Exercise the same checker on a real pair of public releases and a labelled simulation."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from .brief import init_brief
from .contract import require
from .feedback import render
from .pull import BRIEF, NEXT, POLICY, advance, inspect_pair

DEMO_POLICY = Path(__file__).with_name("starter") / POLICY
ARTICLE = "brief.md"


def _replace(folder, name, old, new):
    p = folder / name
    text = p.read_text(encoding="utf-8")
    require(text.count(old) == 1, "unexpected example layout")
    p.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def _apply(src, dst, data_name, data):
    """Apply one reviewed edition to a new working copy, never a user's files."""
    proposed = advance(src)
    shutil.copytree(src, dst)
    (dst / BRIEF).write_text(proposed, encoding="utf-8", newline="\n")
    (dst / NEXT).unlink()
    (dst / data_name).write_bytes(data)


def trial_text(result):
    lines = ["Two updates. Three marked claims per run."]
    for row in result["runs"]:
        outcome = "PASS"
        if row["annotations"]:
            item = row["annotations"][0]
            outcome = f"REVIEW  {item['file']}:{item['line']}  expected {item['value']}"
        lines.append(f"{row['head']:12}  {row['source']:10}  {outcome}")
    lines.append("Keep the October quotation on line 4. The second update is simulated.")
    lines.append("Open README.md in the new directory to repeat each check.")
    return "\n".join(lines)


def trial(directory):
    """Build only new local snapshots. Each inspection gets a fresh workspace."""
    dest = Path(directory)
    require(not dest.exists() and not dest.is_symlink(), "choose a new trial directory")
    dest.mkdir(mode=0o700)
    base = dest / "00-base"
    init_brief(base)
    # The October baseline includes an explicit approval of the November projection.
    csv = "2026-11.csv"
    incoming = (base / csv).read_bytes()
    (base / csv).unlink()
    config = (base / BRIEF).read_text(encoding="utf-8")
    first = config.index("[editions.2026-11-12]")
    last = config.index("[scope]")
    (base / NEXT).write_text(config[first:last], encoding="utf-8", newline="\n")
    config = (config[:first] + config[last:]).replace('after = "2026-11-12"', 'after = "2026-10-15"')
    (base / BRIEF).write_text(config, encoding="utf-8", newline="\n")
    (base / POLICY).write_bytes(DEMO_POLICY.read_bytes())
    stale = dest / "01-stale"
    fixed = dest / "02-fixed"
    _apply(base, stale, csv, incoming)
    shutil.copytree(stale, fixed)
    _replace(fixed, ARTICLE, "<!--rl:aug-->+0.1%", "<!--rl:aug-->0.0%")
    _replace(fixed, ARTICLE, "intentionally awaiting an edit", "aligned with its selected edition")
    reviewed = dest / "02-reviewed"
    shutil.copytree(fixed, reviewed)
    simulated = incoming.replace(b"2026-07,0.4,", b"2026-07,0.5,")
    require(simulated != incoming, "unexpected projection")
    approval = f"""[editions.2099-01-01]
path = "simulation.csv"
sha256 = "{hashlib.sha256(simulated).hexdigest()}"
revision = "Simulation only. No such ONS release."
captured_at = "2099-01-01T00:00:00Z"
completeness = "complete"
evidence = "Two tutorial rows. July was changed artificially to exercise another edit."
"""
    (reviewed / NEXT).write_text(approval, encoding="utf-8", newline="\n")
    update = dest / "03-revision"
    repaired = dest / "04-repaired"
    _apply(reviewed, update, "simulation.csv", simulated)
    _replace(
        update, ARTICLE, "# Two months of UK real GDP", "# Simulation only · artificial July value"
    )
    _replace(update, ARTICLE, "aligned with its selected edition", "awaiting a simulated edit")
    shutil.copytree(update, repaired)
    _replace(repaired, ARTICLE, "<!--rl:jul-->+0.4%", "<!--rl:jul-->+0.5%")
    _replace(repaired, ARTICLE, "awaiting a simulated edit", "aligned with the simulation")
    output = []
    for source, head, kind, line, value in (
        (base, stale, "historical", 3, "0.0%"),
        (base, fixed, "historical", None, None),
        (reviewed, update, "simulation", 5, "0.5%"),
        (reviewed, repaired, "simulation", None, None),
    ):
        result = inspect_pair(source, head, public=True)
        expected = [] if line is None else [dict(file=ARTICLE, line=line, kind="number", value=value)]
        require(
            result["checked"] == 3
            and result["advanced"]
            and result["review"] == result["exit"] == len(expected)
            and result["annotations"] == expected,
            "unexpected trial outcome",
        )
        summary, _ = render(result)
        (dest / (head.name + ".md")).write_text(
            f"Practice run · {kind}\n\n" + summary, encoding="utf-8"
        )
        output.append(
            dict(
                base=source.name,
                head=head.name,
                source=kind,
                exit=result["exit"],
                checked=result["checked"],
                annotations=expected,
            )
        )
    (dest / "README.md").write_text(
        """# Check two updates

Each numbered directory is a separate checkout. Read 01-stale.md and compare 01-stale/brief.md to 02-fixed/brief.md. Only line 3 needs a numeric edit. The original quote on line 4 stays. The approved input for that comparison is in 00-base.

02-reviewed represents a separate human approval of a **simulation**. The next two snapshots change July artificially, using a fictional date in 2099. They are not ONS data releases. Open 03-revision.md to find the second edit. The summaries demonstrate an explicitly allowed public sample.

From this folder, rerun these commands after installing the reviewed wheel:

    reckonlint pr 00-base 01-stale --public
    reckonlint pr 00-base 02-fixed --public
    reckonlint pr 02-reviewed 03-revision --public
    reckonlint pr 02-reviewed 04-repaired --public

Expect 1, 0, 1, 0. For a private check, omit --public. See SOURCE.md in each folder for the original pair and attribution. The trial does not send results anywhere.
""",
        encoding="utf-8",
    )
    return {"schema": "reckonlint-trial/1", "runs": output}
