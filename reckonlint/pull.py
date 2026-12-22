"""Compare two stable local exports using only policy anchored in the base.

No Git operation, remote fetch, import of project code or existing journal.
Only the final, sanitized result can reach the runner formatter.
"""

from __future__ import annotations

import hashlib
import math
import re
import stat
import tempfile
import time
import tomllib
from pathlib import Path

from . import __version__, project
from .brief import _read_editions, brief
from .contract import (
    META,
    Paused,
    Problem,
    dump,
    exact,
    identifier,
    label,
    local_file,
    parse,
    require,
    validate,
)
from .feedback import MAX_ANNOTATIONS, alert, empty, safe_target
from .markers import marked_lines
from .storage import default_unit

BRIEF = "reckonlint.toml"
NEXT = "reckonlint.next.toml"
POLICY = "reckonlint-ci.toml"
PLAN = "reckonlint-plan.json"
FLOW = ".github/workflows/reckonlint.yml"
WHEEL = f"tooling/reckonlint/reckonlint-{__version__}-py3-none-any.whl"


class Invalid(Exception):
    """Only these trusted categories can appear in a redacted diagnostic."""


class Hold(Exception):
    """Static codes only. Operator intervention required."""


def ensure(ok, code):
    if not ok:
        raise Hold(code)


def root(path):
    d = Path(path)
    require(d.is_dir() and not d.is_symlink(), "use a local export directory")
    return d.resolve(strict=True)


def locate(folder, name, *, optional=False):
    """Refuse aliases, checkout internals, special files and links, even on a missing leaf."""
    require(label(name) and "\\" not in name and ":" not in name, "invalid path")
    require(all(c.isprintable() for c in name), "invalid path characters")
    path = Path(name)
    require(not path.is_absolute() and path.as_posix() == name and path.parts, "use a relative path")
    f = folder
    for part in path.parts:
        require(part not in (".", "..") and part.lower() != ".git", "unsafe path")
        f = f / part
        require(not f.is_symlink(), "symlink refused")
    try:
        mode = f.stat()
    except FileNotFoundError:
        if optional:
            return None
        raise
    require(stat.S_ISREG(mode.st_mode) and mode.st_nlink == 1, "use a regular checkout file")
    return local_file(folder, name)


def control(folder, name, limit):
    f = locate(folder, name, optional=True)
    if f is None:
        return None
    require(f.stat().st_size <= limit, "configuration exceeds unit budget")
    with f.open("rb") as stream:
        data = stream.read(f.stat().st_size + 1)
    require(len(data) <= limit, "configuration exceeds unit budget")
    return data


def toml(b):
    require(isinstance(b, bytes), "missing input")
    return tomllib.loads(b.decode("utf-8"))


def publish_rules(raw):
    if raw is None:
        return {}
    spec = toml(raw)
    exact(spec, ["schema", "publish"])
    require(spec["schema"] == "reckonlint-pr/1", "unsupported policy")
    rules = spec["publish"]
    require(isinstance(rules, dict) and rules, "declare public locations")
    for k, rule in rules.items():
        require(identifier(k), "bad marker")
        exact(rule, ["file", "show"])
        require(rule["show"] in ("location", "value") and safe_target(rule["file"]), "unsafe target")
    return rules


def append_spec(config, candidate):
    """Accept exactly one reviewed edition and the chronological window move."""
    exact(candidate, ["editions"])
    entries = candidate["editions"]
    require(isinstance(entries, dict) and len(entries) == 1, "one next edition required")
    day, spec = next(iter(entries.items()))
    before = config["after"]
    require(day > before, "edition must advance")
    new = {**config, "before": before, "after": day, "editions": {**config["editions"], day: spec}}
    _, _, versions = _read_editions(new)
    s = versions[day]
    require(
        s["state"] == "available"
        and s["completeness"] == "complete"
        and label(s.get("evidence"))
        and s.get("sha256")
        and s["rights"]["reuse"] != "unknown"
        and not set(META) - s["scope"].keys(),
        "review provenance, coverage, digest and permission",
    )
    require(
        all(spec["path"] != v.get("path") for v in config["editions"].values()), "use a new CSV path"
    )
    return new


def advance(folder, *, unit_bytes=None):
    """Return a proposed TOML file. The caller controls review and installation."""
    d = root(folder)
    limit = default_unit() if unit_bytes is None else unit_bytes
    require(type(limit) is int and limit > 0, "invalid unit budget")
    now = control(d, BRIEF, limit)
    template = control(d, NEXT, limit)
    c = toml(now)
    _, _, versions = _read_editions(c)
    require(all(s["state"] == "available" for s in versions.values()), "review source status")
    proposed = append_spec(c, toml(template))
    text = now.decode("utf-8")
    for field in ("before", "after"):
        pattern = rf'(?m)^([ \t]*{field}[ \t]*=[ \t]*)"[^"\r\n]+"([ \t]*(?:#.*)?\r?)$'
        text, n = re.subn(
            pattern, lambda m, field=field: m[1] + '"' + proposed[field] + '"' + m[2], text
        )
        require(n == 1, "use one double-quoted date per line")
    text = text.rstrip("\r\n") + "\n\n" + template.decode("utf-8")
    require(dump(tomllib.loads(text)) == dump(proposed), "unexpected TOML layout")
    return text


def check_article(path, limit, budget):
    for _ in marked_lines(path, limit, budget=budget):
        pass


def available(s):
    ensure(s["state"] == "available", "availability")
    ensure(s["rights"]["reuse"] != "unknown", "permission")
    ensure(
        s["completeness"] == "complete"
        and label(s.get("evidence"))
        and set(META) <= s["scope"].keys(),
        "coverage",
    )


def sha(f, budget):
    dig = hashlib.sha256()
    with f.open("rb") as fh:
        while block := fh.read(1024 * 1024):
            budget()
            dig.update(block)
    return dig.hexdigest()


def pin_pair(a, b, name, expected, budget, *, new=False):
    prior = locate(a, name, optional=new)
    if prior is not None:
        old = sha(prior, budget)
        if expected and old != expected:
            raise Invalid("integrity")
        expected = old
    ensure(expected, "digest")
    if sha(locate(b, name), budget) != expected:
        raise Invalid("integrity")


def controls(a, b, limit, budget):
    raw = {}
    for name in (BRIEF, PLAN, POLICY, NEXT, FLOW):
        budget()
        raw[name] = [control(d, name, limit) for d in (a, b)]
    ensure(any(raw[k][0] is not None for k in (BRIEF, PLAN)), "empty")
    for key in (BRIEF, PLAN):
        ensure((raw[key][0] is None) == (raw[key][1] is None), "registry")
    ensure(raw[POLICY][0] == raw[POLICY][1] and raw[FLOW][0] == raw[FLOW][1], "policy")
    wheels = [locate(d, WHEEL, optional=True) for d in (a, b)]
    ensure((wheels[0] is None) == (wheels[1] is None), "policy")
    if wheels[0] is not None:
        ensure(sha(wheels[0], budget) == sha(wheels[1], budget), "policy")
    ensure(raw[PLAN][0] == raw[PLAN][1], "rules")
    ensure(raw[BRIEF][0] is not None or raw[NEXT] == [None, None], "registry")
    return raw


def check_series(a, b, raw, rules, tmp, limit, budget):
    trusted = toml(raw[BRIEF][0])
    proposed = toml(raw[BRIEF][1])
    _, _, prior = _read_editions(trusted)
    ensure(trusted["claims"] and isinstance(trusted["claims"], dict), "empty")
    for s in prior.values():
        available(s)
    moving = dump(proposed) != dump(trusted)
    if moving:
        ensure(dump(proposed.get("claims")) == dump(trusted["claims"]), "registry")
        ensure(raw[NEXT][0] is not None, "approval")
        try:
            wanted = append_spec(trusted, toml(raw[NEXT][0]))
        except (ValueError, KeyError, TypeError) as error:
            raise Hold("approval") from error
        ensure(dump(wanted) == dump(proposed), "rules")
        ensure(raw[NEXT][1] is None, "approval")
    else:
        ensure(raw[NEXT][0] == raw[NEXT][1], "approval")
        if raw[NEXT][0] is not None:
            try:
                pending = append_spec(trusted, toml(raw[NEXT][0]))
            except (ValueError, KeyError, TypeError) as error:
                raise Hold("approval") from error
            future = pending["editions"][pending["after"]]
            ensure(locate(b, future["path"], optional=True) is None, "approval")
        wanted = trusted
    _, _, sources = _read_editions(wanted)
    files = set()
    for key, binding in trusted["claims"].items():
        file = binding.get("article", trusted["article"])
        require(file.lower().endswith((".md", ".markdown")), "choose Markdown articles")
        files.add(file)
        if key in rules:
            require(file == rules[key]["file"], "public location disagrees with registration")
    require(rules.keys() <= trusted["claims"].keys(), "unknown public marker")
    if rules:
        ensure(trusted["rights"]["reuse"] == "permitted", "permission")
    used = set()
    for day, s in sources.items():
        available(s)
        name = s["path"]
        ensure(s.get("sha256"), "digest")
        require(
            name not in used | files | {BRIEF, NEXT, POLICY, PLAN, FLOW}, "use separate input paths"
        )
        used.add(name)
        pin_pair(a, b, name, s["sha256"], budget, new=day not in prior)
    for file in files:
        path = locate(b, file)
        try:
            check_article(path, limit, budget)
        except (Problem, UnicodeError) as error:
            raise Invalid("article") from error
    data = brief(b / BRIEF, tmp, unit_bytes=limit, seconds=budget())
    ensure(data["current"] and data["phase"] == "done" and "items" in data, "incomplete")
    require(data["config_sha256"] == hashlib.sha256(raw[BRIEF][1]).hexdigest(), "changed during read")
    ensure(data["checked"] == data["claims"] == len(trusted["claims"]) > 0, "incomplete")
    alerts = []
    if not data["hold"]:
        for key, item in data["items"].items():
            if len(alerts) == MAX_ANNOTATIONS:
                break
            if item["action"] == "review" and key in rules:
                alerts.append(alert(item, rules[key]))
    return dict(
        checked=data["checked"],
        review=data["review"],
        hold=data["hold"],
        matched_update=data["matches_update"],
        annotations=alerts,
        advanced=moving,
    )


def check_plan(a, b, raw, tmp, limit, budget):
    """Replay an explicitly registered full plan. Never read a rule from the proposal."""
    manifest = validate(parse(raw))
    for side in ("before", "after"):
        for s in manifest[side].values():
            available(s)
            if "path" in s:
                pin_pair(
                    a,
                    b,
                    s["path"],
                    s.get("sha256"),
                    budget,
                    new=side == "after" and bool(s.get("sha256")),
                )
            else:
                require("rows" in s, "a fresh CI workspace cannot use a private object")
    summary = project.run(manifest, tmp, root=b, unit_bytes=limit, seconds=budget())
    ensure(
        summary["current"]
        and summary["phase"] == "done"
        and summary["claims"] == summary["checked"] > 0,
        "incomplete",
    )
    return dict(
        checked=summary["checked"],
        review=summary["review"] - summary["unknown"],
        hold=summary["unknown"],
    )


def inspect_pair(base, head, *, public=False, seconds=None, unit_bytes=None):
    """Fail closed with a bounded result. Never forward untrusted text or exception details."""
    try:
        started = time.monotonic()
        require(type(public) is bool, "public must be explicit")
        if seconds is not None:
            require(
                type(seconds) in (int, float) and math.isfinite(seconds) and seconds >= 0,
                "invalid budget",
            )

        def budget():
            if seconds is not None:
                left = seconds - (time.monotonic() - started)
                ensure(left > 0, "budget")
                return left
            return None

        budget()
        limit = default_unit() if unit_bytes is None else unit_bytes
        require(type(limit) is int and limit > 0, "invalid limit")
        a, b = root(base), root(head)
        require(not a.is_relative_to(b) and not b.is_relative_to(a), "use separate exports")
        raw = controls(a, b, limit, budget)
        rules = publish_rules(raw[POLICY][0])
        ensure(not rules or raw[BRIEF][0] is not None, "registry")
        result = empty(0, "clean")
        with tempfile.TemporaryDirectory(prefix="reckonlint-") as temp:
            # Nothing is ever read back from a previous PR, including previous green results.
            if raw[BRIEF][0] is not None:
                result.update(check_series(a, b, raw, rules, Path(temp) / "articles", limit, budget))
            if raw[PLAN][0] is not None:
                counts = check_plan(a, b, raw[PLAN][0], Path(temp) / "plan", limit, budget)
                for k, n in counts.items():
                    result[k] += n
                result["calculated"] = counts["checked"]
            budget()
        if result["hold"] or not public:
            result["annotations"] = []
        result["omitted"] = result["review"] - len(result["annotations"])
        if result["hold"]:
            result.update(exit=2, reason="evidence")
        elif result["review"]:
            result.update(exit=1, reason="review")
        return result
    except Invalid as error:
        return empty(3, error.args[0])
    except Hold as error:
        return empty(2, error.args[0])
    except (Paused, MemoryError, TimeoutError):
        return empty(2, "budget")
    except FileNotFoundError:
        return empty(3, "missing")
    except (Problem, ValueError, UnicodeError, KeyError, TypeError):
        return empty(3, "invalid")
    except Exception:
        return empty(3, "runtime")
