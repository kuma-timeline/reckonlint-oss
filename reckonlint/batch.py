"""Run an explicitly ordered local JSONL queue with one private directory per project."""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

from .contract import Paused, exact, identifier, label, local_file, parse, require
from .project import resume, run
from .storage import private_dir


def batch(queue, root, **limits):
    """Emit one outcome per physical line in priority order, ready to resume individually.

    Plans and their relative files are local trusted inputs. Malformed items leave
    later projects runnable. Use separate processes for parallel independent projects.
    """
    path = Path(queue).resolve()
    root = Path(root)
    private_dir(root)
    with path.open("rb") as f:
        require(path.stat().st_size > 0, "empty batch queue")
        for line, raw in enumerate(f, 1):
            try:
                command = parse(raw)
                exact(command, ["project"], ["plan", "resume"])
                project = command["project"]
                require(identifier(project), "invalid project")
                require(("plan" in command) != ("resume" in command), "choose one operation")
                w = root / ("p-" + project)
                if "plan" in command:
                    require(label(command["plan"]), "missing plan")
                    manifest = local_file(path.parent, command["plan"])
                    spec = parse(manifest.read_bytes())
                    require(
                        isinstance(spec, dict) and spec.get("project") == project, "project mismatch"
                    )
                    info = run(spec, w, root=manifest.parent, **limits)
                else:
                    require(label(command["resume"]), "missing job")
                    info = resume(w, command["resume"], **limits)
                    require(info["project"] == project, "project mismatch")
                status = (
                    2
                    if info["phase"] != "done" or info["unknown"] or not info["current"]
                    else int(bool(info["review"]))
                )
                yield dict(line=line, exit=status, result=info)
            except Paused:
                yield dict(line=line, exit=2, error="capture paused, inspect local space")
            except (
                ValueError,
                TypeError,
                OSError,
                csv.Error,
                sqlite3.Error,
                RecursionError,
                OverflowError,
            ) as e:
                yield dict(line=line, exit=3, error=type(e).__name__)
