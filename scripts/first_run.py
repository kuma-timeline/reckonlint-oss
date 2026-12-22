"""Time a local scripted first run from a trusted wheel. Does not measure human effort."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter


def check(condition, message):
    if not condition:
        raise ValueError(message)


def trial(wheel, expected):
    wheel = wheel.resolve()
    start = perf_counter()
    check(hashlib.sha256(wheel.read_bytes()).hexdigest() == expected, "digest mismatch")
    events = []

    def run(name, code, *cmd):
        now = perf_counter()
        p = subprocess.run(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True)
        events.append(dict(stage=name, seconds=perf_counter() - now, exit=p.returncode))
        check(
            p.returncode == code,
            f"{name} expected {code}, got {p.returncode}. Check venv, pip and input.",
        )
        return p.stdout

    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        env = {
            k: v
            for k, v in os.environ.items()
            if k in ("PATH", "SYSTEMROOT", "WINDIR", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP")
        }
        env.update(
            HOME=str(work),
            USERPROFILE=str(work),
            PYTHONNOUSERSITE="1",
            PIP_NO_INDEX="1",
            PIP_DISABLE_PIP_VERSION_CHECK="1",
        )
        venv = work / "isolated"
        bin_dir = venv / ("Scripts" if os.name == "nt" else "bin")
        py = bin_dir / ("python.exe" if os.name == "nt" else "python")
        tool = bin_dir / ("reckonlint.exe" if os.name == "nt" else "reckonlint")
        run("venv", 0, sys.executable, "-I", "-m", "venv", venv)
        run(
            "install",
            0,
            py,
            "-I",
            "-m",
            "pip",
            "--isolated",
            "--disable-pip-version-check",
            "install",
            "--no-index",
            "--no-cache-dir",
            "--no-deps",
            wheel,
        )
        setup_seconds = perf_counter() - start
        run("init", 0, tool, "init", "news")
        first = json.loads(run("first", 1, tool, "brief", "news", "--html", "a.html"))
        seconds = perf_counter() - start
        check(
            (first["review"], first["keep"], first["hold"]) == (1, 2, 0),
            "unexpected article decisions",
        )
        check(
            first["items"]["aug"]["line"] == 3 and first["items"]["aug"]["action"] == "review",
            "unexpected article target",
        )
        check(b"brief.md#L3" in (work / "a.html").read_bytes(), "report missing target")
        article = work / "news/brief.md"
        s = article.read_text(encoding="utf8")
        article.write_text(s.replace("+0.1%", "0.0%", 1), encoding="utf8")
        updated = json.loads(run("edited", 0, tool, "brief", "news"))
        check(updated["matches_update"] == 1 and updated["changes"] == 1, "lost revision")
        run("strict", 1, py, "-IB", "-m", "reckonlint", "brief", "news", "--strict")
        run(
            "independent_rebuild",
            0,
            tool,
            "verify",
            updated["job"],
            "--rebuild",
            "--work",
            "news/.reckonlint-brief",
        )
        rounds = json.loads(run("trial", 0, tool, "trial", "walkthrough"))["runs"]
        check([r["exit"] for r in rounds] == [1, 0, 1, 0], "unexpected trial sequence")
        template = work / "walkthrough"
        paths = [
            ("00-base", "01-stale"),
            ("00-base", "02-fixed"),
            ("02-reviewed", "03-revision"),
            ("02-reviewed", "04-repaired"),
        ]
        for (base, head), code, line in zip(paths, (1, 0, 1, 0), (3, None, 5, None), strict=True):
            summary = work / (head + ".md")
            summary.touch()
            env["GITHUB_STEP_SUMMARY"] = str(summary)
            output = run(
                head, code, tool, "pr", template / base, template / head, "--github", "--public"
            )
            parts = output.decode("utf-8").splitlines()
            counts = json.loads(parts[0])
            check(
                counts["checked"] == 3 and counts["exit"] == code and counts["advanced"],
                "unexpected coverage",
            )
            check(len(parts) == 1 + code, "unexpected annotation count")
            if line is not None:
                check(
                    f"::error file=brief.md,line={line},title=" in parts[1],
                    "wrong annotation location",
                )
            check(summary.read_text(encoding="utf-8").startswith("## ReckonLint"), "missing summary")
        minimal = run("counts", 1, tool, "pr", template / "00-base", template / "01-stale")
        check(
            b"brief.md" not in minimal and not json.loads(minimal)["annotations"],
            "unexpected disclosure",
        )
        run("advance", 0, tool, "advance", template / "02-reviewed", "--out", "proposal.toml")
        check(
            (work / "proposal.toml").read_bytes()
            == (template / "04-repaired" / "reckonlint.toml").read_bytes(),
            "unexpected proposal",
        )
        run("protect", 3, tool, "advance", template / "02-reviewed", "--out", "proposal.toml")
        src = work / "news"
        ledger = src / ".reckonlint-brief"

        def size(d):
            return sum(p.stat().st_size for p in d.rglob("*") if p.is_file())

        return dict(
            schema="first-run/1",
            python=platform.python_version(),
            platform=platform.system(),
            sqlite=sqlite3.sqlite_version,
            sha256=expected,
            wheel_bytes=wheel.stat().st_size,
            events=events,
            seconds_to_first_review=seconds,
            ledger_after_edit_bytes=size(ledger),
            venv_including_pip_bytes=size(venv),
            review_before=first["review"],
            review_after=updated["review"],
            setup_seconds=setup_seconds,
            scripted_total_seconds=perf_counter() - start,
            trial_statuses=[r["exit"] for r in rounds],
            hosted_ci=False,
            manual_minutes=None,
            external_user=False,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("wheel", type=Path)
    p.add_argument("--sha256", required=True)
    args = p.parse_args()
    print(json.dumps(trial(args.wheel, args.sha256), sort_keys=True))
