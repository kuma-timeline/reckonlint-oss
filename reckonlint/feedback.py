"""Minimal GitHub command and Markdown renderer. No arbitrary output fields."""

from __future__ import annotations

import os
import re
import stat
import sys
import unicodedata
from pathlib import Path

from .contract import dump, require

MAX_ANNOTATIONS = 10
SUMMARY_BYTES = 16384
STATUS = ("Pass", "Review", "Hold", "Error")
GUIDANCE = {
    "clean": "All registered checks passed. Confirm coverage and surrounding prose.",
    "review": "Inspect affected numbers or calculations locally. Keep correctly dated quotations.",
    "evidence": "Some evidence is incomplete or ambiguous. Reconcile the selected rows first.",
    "empty": "No trusted checks. Register at least one claim on the base.",
    "registry": "Registration changed. Restore coverage or review the registry separately.",
    "policy": "Review the reporting policy or workflow separately on the protected base.",
    "rules": "Restore the approved rules, previous editions and exact next metadata.",
    "approval": "Review the next edition on the protected base before advancing.",
    "permission": "Check source permissions and the public reporting policy locally.",
    "digest": "Bind each edition to reviewed bytes before using this check.",
    "availability": "Check source status and withdrawals before using this edition.",
    "coverage": "Document scope, exceptions and completeness for the selected releases.",
    "incomplete": "The check did not finish. Inspect the local job and rerun with enough resources.",
    "budget": "Resource budget exhausted. Review limits locally and rerun the full check.",
    "missing": "A required file is missing. Check the export and its registered paths.",
    "invalid": "Check configuration, digests, markers, units and file paths locally.",
    "integrity": "A reviewed file changed. Restore it and register a new edition for revisions.",
    "article": "Check whole literals, missing or duplicated markers and the supported Markdown subset. Run the article check locally.",
    "runtime": "Check the runner, file access and available resources locally.",
    "output": "The job summary could not be recorded. No successful check is available.",
}
KINDS = {
    "number": "Check the marked number against the selected edition.",
    "rank": "Check the position against the registered table and tie rule.",
    "tie": "Check the tie count and the stated position before editing.",
    "quote": "Check the quotation against its fixed edition.",
    "scope": "Check the definition, scope or footnote before editing.",
    "membership": "Check the selected population before editing.",
}
VALUE = re.compile(r"-?[0-9]+(?:\.[0-9]+)?%?")


def safe_target(s):
    # Deliberately smaller than the local input language. No Markdown, workflow
    # properties, ANSI controls, URL syntax or implicit path normalization.
    return (
        type(s) is str
        and 0 < len(s.encode("utf-8")) <= 180
        and unicodedata.normalize("NFC", s) == s
        and all(c.isalnum() or c in "/._-" for c in s)
        and all(p and p not in (".", "..") and p.casefold() != ".git" for p in s.split("/"))
        and s.lower().endswith((".md", ".markdown"))
    )


def empty(code, reason):
    require(reason in GUIDANCE, "unknown outcome")
    return dict(
        schema="reckonlint-pr-report/1",
        exit=code,
        reason=reason,
        checked=0,
        review=0,
        hold=0,
        calculated=0,
        matched_update=0,
        advanced=False,
        annotations=[],
        omitted=0,
    )


def _value(after):
    # Strip presentation choices from the article. Only show the evidence value.
    signless = after.removeprefix("+")
    suffix = "%" if signless.endswith("%") else ""
    x = signless.removesuffix(suffix)
    if "." in x:
        x = x.rstrip("0").rstrip(".")
    if suffix and "." not in x:
        x += ".0"
    display = x + suffix
    return display if len(display) <= 40 and VALUE.fullmatch(display) else None


def alert(item, permission):
    state = item["state"]
    kind = "number" if item["edition"] == "latest" else "quote"
    if "rank" in item:
        if any(n != item["rank"]["tied"] for n in item["tied"].values()):
            kind = "tie"
        elif item["edition"] == "latest":
            kind = "rank"
    if state == "scope_or_definition_changed":
        kind = "scope"
    elif state == "set_membership_changed" or "main:members" in item["reasons"]:
        kind = "membership"
    value = None
    if (
        permission["show"] == "value"
        and kind in ("quote", "number", "rank")
        and item["after"] is not None
        and "after:expected_mismatch" in item["reasons"]
    ):
        value = _value(item["after"])
    return dict(file=permission["file"], line=item["line"], kind=kind, value=value)


def _escape(s):
    return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _property(s):
    return _escape(s).replace(":", "%3A").replace(",", "%2C")


def render(r):
    code = r["exit"]
    require(type(code) is int and code in range(4), "bad status")
    for label in ("checked", "review", "hold", "calculated", "matched_update", "omitted"):
        n = r[label]
        require(type(n) is int and 0 <= n <= 2**63 - 1, "bad count")
    items = r["annotations"]
    require(len(items) <= MAX_ANNOTATIONS and (not items or code == 1), "bad annotation count")
    require(r["review"] == r["omitted"] + len(items), "missing alerts")
    lines = [
        f"## ReckonLint · {STATUS[code]}",
        "",
        GUIDANCE[r["reason"]],
        "",
        "| Checked | Review | Hold | Matches update | Full plan checks |",
        "| ---: | ---: | ---: | ---: | ---: |",
        f"| {r['checked']} | {r['review']} | {r['hold']} | {r['matched_update']} | {r['calculated']} |",
        "",
    ]
    commands = []
    for item in items:
        file, num = item["file"], item["line"]
        require(safe_target(file) and type(num) is int and 1 <= num <= 2147483647, "bad location")
        msg = KINDS[item["kind"]]
        value = item["value"]
        if value is not None:
            require(len(value) <= 40 and VALUE.fullmatch(value), "bad value")
            msg += " Expected " + value + "."
        lines.append(f"- {chr(96)}{file}#L{num}{chr(96)} — {msg}")
        commands.append(f"::error file={_property(file)},line={num},title=ReckonLint::{_escape(msg)}")
    if r["omitted"]:
        lines.extend(
            ["", f"{r['omitted']} review item(s) have no public annotation. Inspect locally."]
        )
    lines.extend(
        ["", "Use the recorded exit status. A hold or error may precede any row checks.", ""]
    )
    summary = "\n".join(lines)
    require(len(summary.encode("utf-8")) <= SUMMARY_BYTES, "summary limit")
    return summary, commands


def _record(path, summary, roots):
    """Own one fresh per-step command file outside the checkouts."""
    p = Path(path)
    require(p.is_absolute() and not p.is_symlink() and p.is_file(), "unsafe summary")
    require(
        not any(p.resolve().is_relative_to(Path(root).resolve()) for root in roots), "unsafe summary"
    )
    for parent in p.parents:
        require(not parent.is_symlink(), "unsafe parent")
    fd = os.open(
        p, os.O_WRONLY | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    )
    with os.fdopen(fd, "wb") as fp:
        s = os.fstat(fp.fileno())
        require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and not s.st_size, "use a fresh summary")
        fp.write(summary.encode("utf-8"))


def emit_result(result, *, github, roots):
    if not github:
        sys.stdout.buffer.write((dump(result) + "\n").encode("utf-8"))
        return result["exit"]
    try:
        summary, commands = render(result)
        _record(os.environ["GITHUB_STEP_SUMMARY"], summary, roots)
    except Exception:
        print(
            "ReckonLint error. Use a fresh runner summary outside the input directories.",
            file=sys.stderr,
        )
        return 3
    # No proposed text, titles, URLs, filing IDs or input diagnostics enter stdout.
    public = {k: v for k, v in result.items() if k != "annotations"}
    sys.stdout.buffer.write(("\n".join([dump(public), *commands]) + "\n").encode("utf-8"))
    return result["exit"]
