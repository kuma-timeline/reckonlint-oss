"""Bind explicit, exact numeric literals to a series of dated CSV editions.

This is an adapter. The existing plan evaluator owns comparison, provenance,
coverage, scope, input capture and all seven assessment states.
"""

from __future__ import annotations

import hashlib
import re
import tomllib
from datetime import date
from fractions import Fraction
from pathlib import Path

from . import project
from .contract import (
    META,
    SCHEMA,
    Problem,
    digest,
    exact,
    identifier,
    label,
    local_file,
    numeric,
    rational,
    require,
    strings,
    validate,
    validate_source,
)
from .markers import marked_lines
from .storage import default_unit

STARTER = ("reckonlint.toml", "brief.md", "2026-10.csv", "2026-11.csv", "SOURCE.md")
NUMBER = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?")


def init_brief(directory):
    """Copy the packaged, offline ONS example into a new directory."""
    dest = Path(directory)
    src = Path(__file__).with_name("starter")
    require(not dest.exists() and not dest.is_symlink(), "choose a new tutorial directory")
    dest.mkdir(mode=0o700)
    for name in STARTER:
        with (dest / name).open("xb") as out:
            out.write((src / name).read_bytes())
    return {"created": list(STARTER), "expected_review": ["aug"]}


def _date(v):
    require(isinstance(v, str), 'quote edition dates as "YYYY-MM-DD"')
    try:
        require(date.fromisoformat(v).isoformat() == v, "expected YYYY-MM-DD edition")
    except ValueError as exc:
        raise Problem("expected YYYY-MM-DD edition") from exc
    return v


def _source(config, day, spec):
    _date(day)
    exact(
        spec,
        ["captured_at", "revision", "completeness"],
        ["path", "sha256", "evidence", "scope", "state", "reason"],
    )
    overlay = spec.get("scope", {})
    exact(overlay, [], META)
    src = {
        "schema_id": "brief-csv/1",
        "format": "csv",
        "published_at": day,
        "version": day,
        "origin": config["origin"],
        "rights": config["rights"],
        "extractor": config["extractor"],
        "state": "available",
        **{k: config[k] for k in ("columns", "url") if k in config},
        **spec,
        "scope": {**config["scope"], **overlay},
    }
    validate_source(src, "before")
    # Provisional descriptions can be reviewed in the same ledger. Never
    # silently replace a certified edition if a second file reuses its date.
    if src["state"] != "available":
        src["version"] += "-" + src["state"]
    elif (
        src["completeness"] != "complete"
        or not src.get("evidence")
        or set(META) - src["scope"].keys()
        or src["rights"]["reuse"] == "unknown"
    ):
        src["version"] += "-draft-" + digest(src)
    return src


def _read_editions(config):
    required = [
        "schema",
        "project",
        "origin",
        "extractor",
        "before",
        "after",
        "article",
        "suffix",
        "rights",
        "scope",
        "editions",
        "claims",
    ]
    exact(config, required, ["columns", "url"])
    require(config["schema"] == "reckonlint-brief/1", "expected reckonlint-brief/1")
    require(identifier(config["project"]), "invalid project ID")
    require(label(config["article"]), "specify the article")
    require(config["suffix"] in ("", "%"), 'suffix must be "%" or an empty string')
    exact(config["scope"], [], META)
    a, b = (_date(config[k]) for k in ("before", "after"))
    versions = config["editions"]
    require(
        isinstance(versions, dict) and a in versions and b in versions,
        "declare both comparison editions",
    )
    sources = {k: _source(config, k, v) for k, v in versions.items()}
    require(a <= b == max(sources), "use chronological dates with the newest declared edition last")
    return a, b, sources


def _read_article(path, file, suffix, limit):
    entries = {}
    sha = hashlib.sha256()
    for line, match in marked_lines(path, limit, sha=sha):
        key, shown = match.groups()
        require(key not in entries, f"duplicate article marker on line {line}")
        amount = shown.removesuffix(suffix)
        require(
            shown.endswith(suffix) and NUMBER.fullmatch(amount),
            f"expected an exact decimal and configured suffix on line {line}",
        )
        n = numeric(amount)
        require(n is not None, f"invalid decimal on line {line}")
        entries[key] = {"shown": shown, "line": line, "file": file, "expected": rational(n)}
    return entries, sha.hexdigest()


def _load(config_path, unit_bytes):
    path = Path(config_path)
    if path.is_dir():
        path = path / "reckonlint.toml"
    require(path.is_file() and not path.is_symlink(), "provide a regular local TOML file")
    data = path.read_bytes()
    try:
        c = tomllib.loads(data.decode("utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise Problem("invalid brief TOML, check quotes, tables and duplicate names") from exc
    a, b, sources = _read_editions(c)
    bindings = c["claims"]
    require(isinstance(bindings, dict) and bindings, "register at least one marker")
    by_file = {}
    for key, binding in bindings.items():
        require(identifier(key), "invalid claim ID")
        exact(binding, ["row", "edition"], ["article", "requires", "title", "title_ja", "rank"])
        if "rank" in binding:
            rank = binding["rank"]
            exact(rank, ["method", "tied", "size"])
            require(c["suffix"] == "", "a rank needs a plain integer, without a percent suffix")
            require(rank["method"] in ("competition", "dense"), "declare the rank method")
            require(
                type(rank["tied"]) is int
                and type(rank["size"]) is int
                and 1 <= rank["tied"] <= rank["size"],
                "check rank size and tied count",
            )
        require(label(binding["row"]), "expected a row key")
        require(strings(binding.get("requires", [])), "requires must list unique condition keys")
        edition = binding["edition"]
        require(label(edition) and (edition == "latest" or edition in sources), "unknown edition")
        file = binding.get("article", c["article"])
        require(
            label(file) and all(ord(ch) >= 32 for ch in file) and "#" not in file,
            "invalid article name",
        )
        by_file.setdefault(file, set()).add(key)
    limit = default_unit() if unit_bytes is None else unit_bytes
    require(type(limit) is int and limit > 0, "give a positive --unit-bytes")
    # Fencing a withdrawn series must work even after its CSV and article
    # have been removed. Never carry the old number into a new report.
    withdrawn = next((v for v in sources.values() if v["state"] == "withdrawn"), None)
    meta = {"comparison": [a, b], "config_sha256": digest(data)}
    if withdrawn is not None:
        aliases = {"live"} | {
            "fixed." + v["edition"] for v in bindings.values() if v["edition"] != "latest"
        }
        specs = {sid: withdrawn for sid in sorted(aliases)}
        plan = {
            "schema": SCHEMA,
            "project": c["project"],
            "before": specs,
            "after": specs,
            "claims": [
                {"id": k, "op": "value", "select": {"source": "live", "ids": [v["row"]]}}
                for k, v in bindings.items()
            ],
        }
        return path, validate(plan), {**meta, "withdrawn": True}
    marks = {}
    files = {}
    for file, keys in by_file.items():
        entries, sha = _read_article(local_file(path.parent, file), file, c["suffix"], limit)
        missing = sorted(keys - entries.keys())
        require(not missing, "registered marker missing: " + ", ".join(missing))
        require(set(entries) == keys, "unregistered or misplaced article marker")
        marks.update(entries)
        files[file] = sha
    plan = {
        "schema": SCHEMA,
        "project": c["project"],
        "before": {"live": sources[a]},
        "after": {"live": sources[b]},
        "claims": [],
    }
    for key, rule in bindings.items():
        mark = marks[key]
        edition = rule["edition"]
        latest = edition == "latest"
        sid = "live" if latest else "fixed." + edition
        if not latest:
            src = sources[edition]
            require(
                "sha256" in src or src["state"] not in ("available", "partial"),
                "a fixed edition needs its reviewed CSV sha256",
            )
        for side, day in (("before", a), ("after", b)):
            plan[side][sid] = sources[day if latest else edition]
        if c["suffix"] == "%":
            for side in ("before", "after"):
                unit = plan[side][sid]["scope"].get("unit")
                require(
                    unit is None or unit.strip().casefold() in {"percent", "%", "percentage"},
                    'a % marker needs unit = "percent" in each selected edition',
                )
        mark.update(edition=edition, row=rule["row"])
        claim = {
            "id": key,
            "op": "value",
            "select": {"ids": [rule["row"]], "source": sid},
            "expected": mark["expected"],
            "outputs": [f"{mark['file']}#L{mark['line']}"],
            "title": rule.get("title", rule["row"] + " · " + edition),
            "requires": [{"source": sid, "ids": [note]} for note in rule.get("requires", [])],
        }
        if "rank" in rule:
            spec = rule["rank"]
            require(re.fullmatch(r"[1-9][0-9]*", mark["shown"]), "mark a positive integer rank")
            for side in ("before", "after"):
                src = plan[side][sid]
                require(
                    "sha256" in src or src["state"] not in ("available", "partial"),
                    "a ranked table needs a reviewed CSV sha256",
                )
            mark["rank"] = spec
            claim.update(
                op="rank",
                target=rule["row"],
                ties=spec["method"],
                expected_size=spec["size"],
                select={"source": sid},
                expected={"rank": int(mark["shown"]), "ties": spec["tied"]},
            )
        if "title_ja" in rule:
            claim["title_ja"] = rule["title_ja"]
        plan["claims"].append(claim)
    return (
        path,
        validate(plan),
        {
            **meta,
            "article_sha256": files,
            "suffix": c["suffix"],
            "marks": marks,
            "rights_pending": c["rights"]["reuse"] == "unknown",
        },
    )


def compile_brief(path, *, unit_bytes=None):
    """Return a standard plan. Paths are relative to the TOML file."""
    return _load(path, unit_bytes)[1]


def _decimal(value, suffix, shown):
    """Expand an exact terminating decimal, without shortening a changed digit."""
    if value is None:
        return None
    n = Fraction(value)
    whole, remainder = divmod(abs(n.numerator), n.denominator)
    tail = []
    bound = n.denominator.bit_length()
    while remainder:
        require(len(tail) < bound, "non-terminating value in decimal brief")
        digit, remainder = divmod(remainder * 10, n.denominator)
        tail.append(str(digit))
    display = shown.removesuffix(suffix)
    decimals = len(display.partition(".")[2])
    digits = "".join(tail).ljust(decimals, "0")
    sign = "-" if n < 0 else ("+" if n and shown.startswith("+") else "")
    return sign + str(whole) + ("." + digits if digits else "") + suffix


def _assess(row, info, strict):
    c = row["rule"]
    ident = c["id"]
    mark = info["marks"][ident]
    reasons = set(row["reasons"])
    # This exception is intentionally narrow. A new matching literal must
    # never dismiss a condition, population, coverage or formula change.
    ranking = c["op"] == "rank"
    result = {side: row[side]["value"] for side in ("before", "after")}
    tied = (
        {side: v["ties"] if v is not None else None for side, v in result.items()} if ranking else {}
    )
    aligned = (
        row["state"] == "result_changed"
        and (not ranking or tied["before"] == tied["after"] == c["expected"]["ties"])
        and mark["edition"] == "latest"
        and reasons == {"main:inputs", "calculation:result", "before:expected_mismatch"}
        and result["after"] == c["expected"]
    )
    if (
        info["rights_pending"]
        or row["state"] in ("source_unavailable", "incomplete_or_unknown")
        or any(x.endswith((":withdrawn", ":superseded")) for x in reasons)
    ):
        action = "hold"
    elif aligned and not strict:
        action = "matches_update"
    elif row["requires_review"]:
        action = "review"
    else:
        action = "keep"
    versions = info["comparison"] if mark["edition"] == "latest" else [mark["edition"]] * 2
    return {
        **mark,
        "action": action,
        "state": row["state"],
        "reasons": row["reasons"] + (["rights_pending"] if info["rights_pending"] else []),
        "versions": versions,
        **({"tied": tied} if ranking else {}),
        **{
            side: (
                str(value["rank"])
                if ranking and value is not None
                else _decimal(value, info["suffix"], mark["shown"])
            )
            for side, value in result.items()
        },
    }


def brief(path, work, *, strict=False, full=False, **limits):
    """Check marked literals. Return the article decision alongside raw assessment states."""
    config, plan, info = _load(path, limits.get("unit_bytes"))
    result = project.run(plan, work, root=config.parent, full=full, **limits)
    out = {
        "schema": "reckonlint-brief-report/1",
        "gate": "changes" if strict else "article",
        "job": result["job"],
        "current": result["current"],
        "phase": result["phase"],
        "project": result["project"],
        "checked": result["checked"],
        "claims": result["claims"],
        "exit": 2,
        **{k: v for k, v in info.items() if k != "marks"},
    }
    if info.get("withdrawn"):
        out["hold_reason"] = "withdrawn series, audit only"
        return out
    if result["phase"] != "done" or not result["current"]:
        out["hold_reason"] = result.get("paused", "historical or blocked job")
        return out
    items = {}
    for row in project.results(work, out["job"]):
        items[row["id"]] = _assess(row, info, strict)
    require(items.keys() == info["marks"].keys(), "incomplete marker assessment")
    actions = [item["action"] for item in items.values()]
    review = actions.count("review")
    hold = actions.count("hold")
    out.update(
        review=review,
        hold=hold,
        matches_update=actions.count("matches_update"),
        keep=actions.count("keep"),
        changes=result["review"],
        items=items,
        exit=2 if hold else int(bool(review)),
    )
    return out


def attention(report):
    """Return all unresolved article items with coverage and the full evidence job ID."""
    fields = (
        "gate",
        "phase",
        "current",
        "job",
        "claims",
        "checked",
        "review",
        "hold",
        "keep",
        "matches_update",
        "exit",
        "hold_reason",
    )
    result = {"schema": "reckonlint-attention/1", **{k: report[k] for k in fields if k in report}}
    if "items" in report:
        items = {k: v for k, v in report["items"].items() if v["action"] in ("review", "hold")}
        require(
            report["phase"] == "done"
            and report["current"]
            and report["checked"] == report["claims"] == len(report["items"])
            and len(items) == report["review"] + report["hold"],
            "incomplete action set",
        )
        result["items"] = items
    else:
        require(report["exit"] == 2 and "hold_reason" in report, "missing article check")
    return result


def summary_text(out):
    """Compact terminal output. Escape article paths and suppress source text."""
    lines = [f"{out['project']}  {out['comparison'][0]} -> {out['comparison'][1]}  [{out['gate']}]"]
    if "hold_reason" in out:
        lines.append(f"HOLD  {out['hold_reason']}")
    else:
        lines.append(
            f"{out['checked']} checked  {out['review']} review  {out['hold']} hold  "
            f"{out['matches_update']} match update  {out['keep']} keep"
        )
        order = ("hold", "review", "matches_update", "keep")
        for key, item in sorted(out["items"].items(), key=lambda p: order.index(p[1]["action"])):
            a, b = item["before"] or "?", item["after"] or "?"
            file = item["file"]
            loc = (
                (file if re.fullmatch(r"[A-Za-z0-9_./-]+", file) else ascii(file))
                + "#L"
                + str(item["line"])
            )
            tie_info = ""
            if "tied" in item:
                tie = item["tied"]
                tie_info = (
                    f"  tied {tie['before'] or '?'} -> {tie['after'] or '?'}"
                    f" (expected {item['rank']['tied']}, size {item['rank']['size']})"
                )
            if any(x.endswith(":population_size_mismatch") for x in item["reasons"]):
                tie_info += "  verify population size"
            lines.append(
                f"{item['action'].upper():14} {loc}  {key} ({item['edition']})  "
                f"printed {item['shown']}  evidence {a} -> {b}  [{item['state']}]{tie_info}"
            )
    if out.get("rights_pending"):
        lines.append("HOLD  Review permission for this local use before relying on these checks.")
    lines.append("Job  " + out["job"])
    return "\n".join(lines)
