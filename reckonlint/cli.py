"""The CLI shares all semantics with the Python API. Only machine output goes to stdout."""

from __future__ import annotations

import argparse
import csv
import os
import platform
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import __version__, batch
from . import project as api
from .brief import attention, brief, init_brief, summary_text
from .contract import Paused, Problem, dump, parse, validate
from .draft import draft, write_new
from .packet import acknowledge, packet
from .screen import render
from .storage import available_memory, capacity, default_unit


class CLI(argparse.ArgumentParser):
    def error(self, message):
        self.exit(3, dump({"error": "invalid arguments: see --help"}) + "\n")


def parser():
    p = CLI(prog="reckonlint", description="Offline regression checks for structured evidence")
    p.add_argument("--version", action="version", version=__version__)
    subs = p.add_subparsers(dest="command", required=True)

    def cmd(name, help, *, job=False, work=True):
        s = subs.add_parser(name, help=help)
        if work:
            s.add_argument(
                "--work",
                type=Path,
                default=Path(".reckonlint"),
                help="private workspace for one project",
            )
        if job:
            s.add_argument("job")
        return s

    def limits(s):
        s.add_argument("--batch", type=int, default=4096, help="commit after roughly this many rows")
        s.add_argument("--batches", type=int, help="pause after N durable batches")
        s.add_argument("--seconds", type=float, help="soft work budget after input capture")
        s.add_argument(
            "--unit-bytes",
            type=int,
            help="adjustable per-record memory guard (one file for JSON arrays, maps and Docling)",
        )
        s.add_argument("--reserve", type=int, help="free space reserve in bytes")

    def html(s):
        s.add_argument("--html", type=Path, help="new private .html output path")
        s.add_argument("--lang", choices=["en", "ja"], default="en")
        s.add_argument("--page-size", type=int, default=80)

    def delivery(s):
        s.add_argument(
            "--packet-budget",
            type=int,
            help="emit the run summary and review items together within N UTF-8 bytes",
        )

    s = cmd("pr", "compare two local exports against base registrations", work=False)
    s.add_argument("base", type=Path)
    s.add_argument("head", type=Path)
    s.add_argument(
        "--github", action="store_true", help="write a fresh job summary and approved annotations"
    )
    disclosure = s.add_mutually_exclusive_group()
    disclosure.add_argument(
        "--public",
        action="store_true",
        help="also permit fields explicitly approved by the base policy",
    )
    disclosure.add_argument("--counts", action="store_true", help="force counts only (the default)")
    s.add_argument("--seconds", type=float, help="cooperative time budget")
    s.add_argument("--unit-bytes", type=int, help="configuration, line and input unit budget")
    s = cmd("advance", "preview the next reviewed edition without changing current files", work=False)
    s.add_argument("directory", type=Path, nargs="?", default=Path("."))
    s.add_argument("--out", type=Path, required=True, help="new .toml file in the current directory")
    s = cmd("trial", "replay a real correction and a simulated next release offline", work=False)
    s.add_argument("directory", type=Path)
    s.add_argument(
        "--text", action="store_true", help="show the four editorial decisions in plain text"
    )
    s = cmd("init", "copy a real UK GDP revision into a new local directory", work=False)
    s.add_argument("directory", type=Path)
    s = cmd(
        "draft", "print one CSV edition, or draft an initial TOML file from marked text", work=False
    )
    s.add_argument("csv", help="CSV path under this directory")
    s.add_argument("--date", required=True, help="publication date, YYYY-MM-DD")
    s.add_argument("--article", help="scan a marked article and draft a full config")
    s.add_argument("--project", default="article")
    s.add_argument("--percent", action="store_true", help="literals include the percent sign")
    s.add_argument("--id-column", default="id")
    s.add_argument("--value-column", default="value")
    s.add_argument("--out", type=Path, help="new .toml filename here, otherwise print TOML")
    s.add_argument("--unit-bytes", type=int, help="article line guard")
    s = cmd("brief", "check marked numbers and table ranks against dated CSV files")
    s.add_argument(
        "path",
        type=Path,
        nargs="?",
        default=Path("reckonlint.toml"),
        help="TOML path or its directory",
    )
    s.set_defaults(work=None)
    s.add_argument(
        "--strict",
        action="store_true",
        help="also flag revised results already reflected in the article",
    )
    presentation = s.add_mutually_exclusive_group()
    presentation.add_argument(
        "--text", action="store_true", help="show a compact table instead of JSON"
    )
    presentation.add_argument(
        "--attention",
        action="store_true",
        help="private JSON with every review and hold, coverage and evidence job",
    )
    presentation.add_argument(
        "--counts", action="store_true", help="emit only counts, phase and gate status for CI"
    )
    s.add_argument("--full", action="store_true", help="disable result reuse")
    limits(s)
    html(s)
    cmd("doctor", "show engine and disk capabilities")
    cmd("schema", "write the local JSON Schema for plan editors", work=False)
    cmd("validate", "validate plan structure, without loading rows", work=False).add_argument(
        "plan", type=Path
    )
    demo = cmd("demo", "run the bundled offline exercise")
    demo.set_defaults(work=Path(".reckonlint-demo"))
    html(demo)
    delivery(demo)
    demo.add_argument("--copy-plan", type=Path)
    s = cmd("check", "evaluate a local plan (0 clean, 1 review, 2 unknown, 3 error)")
    s.add_argument("plan", type=Path)
    s.add_argument("--full", action="store_true", help="disable result reuse")
    limits(s)
    html(s)
    delivery(s)
    s = cmd("resume", "continue a captured job", job=True)
    limits(s)
    html(s)
    delivery(s)
    s = cmd("batch", "run local projects in JSONL order, one workspace per project")
    s.add_argument("queue", type=Path)
    limits(s)
    cmd("diff", "stream edition and changed key metadata as JSONL", job=True)
    cmd("impact", "stream review links to affected outputs", job=True)
    cmd("jobs", "list local job IDs as JSONL")
    cmd("status", "inspect job progress", job=True)
    s = cmd("report", "write assessment JSONL, optionally render HTML", job=True)
    s.add_argument("--changes", action="store_true")
    s.add_argument("--claim")
    html(s)
    s = cmd("trace", "stream raw evidence, including historical records, locally", job=True)
    s.add_argument("claim")
    s.add_argument("--changes", action="store_true")
    s = cmd("verify", "validate local bytes and optionally replay from scratch", job=True)
    s.add_argument("--rebuild", action="store_true")
    s.add_argument("--unit-bytes", type=int, help="per-record guard for --rebuild")
    s.add_argument("--reserve", type=int, help="free space reserve in bytes for --rebuild")
    s.add_argument("--batch", type=int, default=4096, help="commit interval for --rebuild")
    s = cmd("packet", "return a private bundle of whole assessments", job=True)
    s.add_argument("--budget", type=int, default=12000, help="UTF-8 bytes, including the final LF")
    s.add_argument(
        "--all", action="store_true", help="also send unchanged results that have never been sent"
    )
    cmd("ack", "record receipt only after successful handoff", job=True).add_argument("receipt")
    s = cmd("review", "append a human review without changing the machine verdict", job=True)
    s.add_argument("claim")
    s.add_argument("decision", choices=["confirmed", "needs_edit", "defer"])
    s.add_argument("--note", required=True)
    cmd("reviews", "private manual review log", job=True)
    cmd("backup", "create a checked copy at a new path").add_argument("target", type=Path)
    return p


def send(v):
    sys.stdout.buffer.write((dump(v) + "\n").encode())


def emit(stream):
    for x in stream:
        send(x)


def main(argv=None):
    args = parser().parse_args(argv)
    w = getattr(args, "work", None)
    command = args.command
    job = getattr(args, "job", None)
    try:
        if command == "pr":
            from .feedback import emit_result
            from .pull import inspect_pair

            out = inspect_pair(
                args.base,
                args.head,
                public=args.public,
                seconds=args.seconds,
                unit_bytes=args.unit_bytes,
            )
            return emit_result(out, github=args.github, roots=(args.base, args.head))
        if command == "advance":
            from .pull import advance

            write_new(args.out, advance(args.directory))
            send({"created": args.out.name, "check_required": True})
            return 0
        if command == "trial":
            from .trial import trial, trial_text

            result = trial(args.directory)
            if args.text:
                print(trial_text(result))
            else:
                send(result)
            return 0
        if command == "init":
            send(init_brief(args.directory))
        elif command == "draft":
            body = draft(
                args.csv,
                args.date,
                article=args.article,
                project=args.project,
                percent=args.percent,
                id_column=args.id_column,
                value_column=args.value_column,
                unit_bytes=args.unit_bytes,
            )
            if args.out:
                write_new(args.out, body)
                send({"created": args.out.name, "coverage": "unknown", "check_required": True})
            else:
                sys.stdout.buffer.write(body.encode())
        elif command == "brief":
            if w is None:
                w = (args.path if args.path.is_dir() else args.path.parent) / ".reckonlint-brief"
            out = brief(
                args.path,
                w,
                strict=args.strict,
                full=args.full,
                batch=args.batch,
                batches=args.batches,
                seconds=args.seconds,
                unit_bytes=args.unit_bytes,
                reserve=args.reserve,
            )
            if args.html and "items" in out:
                out["pages"] = render(
                    w, out["job"], args.html, lang=args.lang, page_size=args.page_size, article=out
                )
            if args.counts:
                send(
                    {
                        k: out[k]
                        for k in (
                            "schema",
                            "gate",
                            "phase",
                            "current",
                            "checked",
                            "claims",
                            "review",
                            "hold",
                            "matches_update",
                            "keep",
                            "changes",
                            "exit",
                        )
                        if k in out
                    }
                )
            elif args.attention:
                send(attention(out))
            elif args.text:
                sys.stdout.buffer.write((summary_text(out) + "\n").encode())
            else:
                send(out)
            return out["exit"]
        elif command == "doctor":
            with closing(sqlite3.connect(":memory:")) as db:
                fts = db.execute("SELECT sqlite_compileoption_used('ENABLE_FTS5')").fetchone()[0]
                try:
                    json_ok = (
                        db.execute(
                            """SELECT json_extract(value,'$.a') FROM json_each('[{"a":1}]')"""
                        ).fetchone()[0]
                        == 1
                    )
                except sqlite3.DatabaseError:
                    json_ok = False
            root = w.absolute()
            while not root.exists():
                root = root.parent
            send(
                {
                    "version": __version__,
                    "python": platform.python_version(),
                    "sqlite": sqlite3.sqlite_version,
                    "fts5": bool(fts),
                    "sqlite_json": json_ok,
                    "cpu_visible": os.cpu_count(),
                    "available_memory_estimate": available_memory(),
                    "default_unit_bytes": default_unit(),
                    "disk": capacity(root),
                }
            )
            return 0 if json_ok else 3
        elif command == "schema":
            send(parse(Path(__file__).with_name("plan.schema.json").read_bytes()))
        elif command == "validate":
            plan = validate(parse(args.plan.read_bytes()))
            send(
                {
                    "project": plan["project"],
                    "structure_valid": True,
                    "rows_checked": False,
                    "claims": len(plan["claims"]),
                }
            )
        elif command == "batch":
            worst = 0
            for event in batch(
                args.queue,
                w,
                batch=args.batch,
                batches=args.batches,
                seconds=args.seconds,
                reserve=args.reserve,
                unit_bytes=args.unit_bytes,
            ):
                send(event)
                sys.stdout.buffer.flush()
                worst = max(worst, event["exit"])
            return worst
        elif command == "impact":
            emit(api.impact(w, job))
        elif command == "diff":
            emit(api.deltas(w, job))
        elif command in ("check", "resume", "demo"):
            if command == "demo":
                demo = Path(__file__).with_name("demo.json")
                if args.copy_plan:
                    with args.copy_plan.open("xb") as f:
                        f.write(demo.read_bytes())
                report = api.run(demo, w)
            else:
                kw = dict(
                    batch=args.batch,
                    batches=args.batches,
                    seconds=args.seconds,
                    reserve=args.reserve,
                    unit_bytes=args.unit_bytes,
                )
                if command == "check":
                    report = api.run(args.plan, w, full=args.full, **kw)
                else:
                    report = api.resume(w, job, **kw)
            job = report["job"]
            if args.html and report["phase"] == "done":
                report["pages"] = render(w, job, args.html, lang=args.lang, page_size=args.page_size)
            if args.packet_budget is not None:
                if not report["current"]:
                    payload = {k: report[k] for k in ("job", "phase", "current")}
                    if len((dump(payload) + "\n").encode()) > args.packet_budget:
                        raise Problem("budget too small for historical status")
                elif report["phase"] == "done":
                    payload = packet(w, job, budget=args.packet_budget, overview=report)
                else:
                    payload = {k: report[k] for k in ("job", "phase", "paused", "batches")}
                    if len((dump(payload) + "\n").encode()) > args.packet_budget:
                        raise Problem("budget too small for progress")
                send(payload)
                if payload.get("blocked"):
                    return 2
            else:
                send(report)
            if report["phase"] != "done" or report["unknown"] or not report["current"]:
                return 2
            if command == "demo":
                return (
                    0
                    if report["states"]
                    == {"result_changed": 2, "scope_or_definition_changed": 1, "unchanged": 2}
                    else 3
                )
            if report["review"]:
                return 1
        elif command == "status":
            send(api.status(w, job))
        elif command == "jobs":
            emit(api.jobs(w))
        elif command == "report":
            if args.html:
                render(w, job, args.html, lang=args.lang, page_size=args.page_size)
            if args.claim and not any(api.results(w, job, only=args.claim)):
                raise Problem("unknown claim")
            emit(api.results(w, job, only=args.claim, changes=args.changes))
        elif command == "trace":
            emit(api.trace(w, job, args.claim, changes=args.changes))
        elif command == "verify":
            send(
                api.verify(
                    w,
                    job,
                    rebuild=args.rebuild,
                    unit_bytes=args.unit_bytes,
                    reserve=args.reserve,
                    batch=args.batch,
                )
            )
        elif command == "packet":
            data = packet(w, job, budget=args.budget, include_all=args.all)
            send(data)
            if data.get("blocked"):
                return 2
        elif command == "ack":
            send(acknowledge(w, job, args.receipt))
        elif command == "review":
            send(api.review(w, job, args.claim, args.decision, args.note))
        elif command == "reviews":
            emit(api.reviews(w, job))
        elif command == "backup":
            send(api.backup(w, args.target))
    except MemoryError:
        print(
            '{"error":"out of memory. Inspect jobs before resuming on a larger device"}',
            file=sys.stderr,
        )
        return 2
    except KeyboardInterrupt:
        print("Interrupted. Use jobs and resume after the last committed batch.", file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 141
    except Paused as exc:
        print(str(exc) + ". Check jobs for a captured job.", file=sys.stderr)
        return 2
    except (
        ValueError,
        TypeError,
        OSError,
        csv.Error,
        sqlite3.Error,
        RecursionError,
        OverflowError,
    ) as exc:
        # Do not echo raw records or a captured credential in CI logs.
        message = (
            str(exc)
            if isinstance(exc, Problem)
            else type(exc).__name__ + ": inspect local input, workspace, and available resources"
        )
        if getattr(args, "counts", False):
            message = "brief check failed, inspect private input and workspace locally"
        print(dump({"error": message}), file=sys.stderr)
        return 3
    return 0


def entry():
    raise SystemExit(main())
