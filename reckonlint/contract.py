"""The wire contract. Strict shapes keep mistakes in a selector from silently widening it."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlsplit

SCHEMA = "reckonlint/1"
STATES = (
    "unchanged",
    "result_changed",
    "set_membership_changed",
    "scope_or_definition_changed",
    "review_required",
    "source_unavailable",
    "incomplete_or_unknown",
)
OPS = frozenset(
    ("value", "text", "sum", "count", "absent", "rank", "ratio", "threshold", "mean", "min", "max")
)
META = (
    "unit",
    "period",
    "region",
    "population",
    "definition",
    "footnote",
    "exception",
    "exclusion",
    "grouping",
)
VALID_IDS = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
NUM = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


class Problem(ValueError):
    """A user-correctable contract error."""


class Paused(RuntimeError):
    """Clean stop between durable units of work."""


def require(ok, message):
    if not ok:
        raise Problem(message)


def pairs(items):
    obj = {}
    for k, v in items:
        require(k not in obj, "duplicate JSON key")
        obj[k] = v
    return obj


def refuse_constant(s):
    raise Problem("non-finite JSON constant")


def parse(s):
    return json.loads(s, object_pairs_hook=pairs, parse_float=str, parse_constant=refuse_constant)


# Reuse the stateless encoder configuration on the per-record path.
_ENCODER = json.JSONEncoder(
    sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
)


def dump(v):
    return _ENCODER.encode(v)


def digest(x):
    if not isinstance(x, bytes):
        x = dump(x).encode()
    return hashlib.sha256(x).hexdigest()


def numeric(v):
    """Use decimal input and exact rational arithmetic, never binary floating point."""
    s = str(v)
    if len(s) > 1024:
        return None
    # Flat registers commonly contain integer strings. Keep these as exact
    # integers in a fold and promote before division. Do not accept Unicode
    # digits, spaces, underscores or units via int()'s more permissive grammar.
    if s.isascii() and s.isdecimal():
        return int(s)
    if NUM.fullmatch(s) is None:
        return None
    _, _, exp = s.lower().partition("e")
    if exp and abs(int(exp)) > 1024:
        return None
    return Fraction(s)


def rational(q):
    if q.denominator == 1:
        return str(q.numerator)
    return f"{q.numerator}/{q.denominator}"


def identifier(v):
    return isinstance(v, str) and VALID_IDS.fullmatch(v) is not None


def label(v):
    return isinstance(v, str) and bool(v.strip()) and "\x00" not in v


def exact(o, required, optional=()):
    require(isinstance(o, dict), "expected an object")
    require(set(required) <= o.keys(), f"missing field(s): {sorted(set(required) - o.keys())}")
    require(set(o) <= set(required) | set(optional), "unexpected field in object")


def strings(a):
    return isinstance(a, list) and all(label(x) for x in a) and len(set(a)) == len(a)


def local_file(root: Path, relative: str):
    p = Path(relative)
    require(not p.is_absolute() and ".." not in p.parts, "input must be under the plan directory")
    here = root.resolve()
    for part in p.parts:
        here = here / part
        require(not here.is_symlink(), "symlink input refused")
    require(
        here.is_file() and here.resolve().is_relative_to(root.resolve()),
        "input missing or outside plan directory",
    )
    return here


def validate_source(s, side):
    exact(
        s,
        [
            "version",
            "state",
            "captured_at",
            "scope",
            "completeness",
            "rights",
            "schema_id",
            "extractor",
        ],
        [
            "published_at",
            "url",
            "origin",
            "rows",
            "path",
            "format",
            "sha256",
            "columns",
            "index",
            "base_sha256",
            "reason",
            "revision",
            "key",
            "evidence",
            "pointer",
            "pinned",
            "mapping",
        ],
    )
    require(label(s["version"]) and label(s["schema_id"]), "version and schema_id are required")
    exact(s["extractor"], ["id", "version"])
    require(all(label(x) for x in s["extractor"].values()), "unidentified extractor")
    for name in ("captured_at", "published_at"):
        if s.get(name) is not None:
            require(label(s[name]), "invalid timestamp")
            when = datetime.fromisoformat(s[name])
            if name == "captured_at":
                require(when.tzinfo is not None, "capture needs timezone")
        elif name == "captured_at":
            raise Problem("capture time missing")
    if "url" in s:
        require(label(s["url"]), "invalid URL")
        u = urlsplit(s["url"])
        require(
            u.scheme == "https"
            and u.hostname
            and not (u.username or u.password or u.query or u.fragment)
            and not any(c.isspace() for c in s["url"]),
            "only public, query-free HTTPS reference URLs",
        )
    for name in ("origin", "revision", "reason", "evidence"):
        if name in s:
            require(label(s[name]), "invalid metadata")
    require(
        s["state"] in ("available", "unavailable", "withdrawn", "partial", "superseded"),
        "bad availability",
    )
    require(s["completeness"] in ("complete", "partial", "unknown"), "bad completeness")
    r = s["rights"]
    exact(r, ["reuse", "basis"], ["attribution"])
    require(
        r["reuse"] in ("local", "permitted", "unknown") and label(r["basis"]),
        "state rights and basis",
    )
    if r["reuse"] == "permitted":
        require(label(r.get("attribution")), "attribution required")
    sc = s["scope"]
    exact(sc, [], META)
    require(all(label(x) for x in sc.values()), "ambiguous scope metadata")
    if "pinned" in s:
        require(s["pinned"] is True and "sha256" in s, "pinned input needs its raw SHA-256")
    present = ("path" in s) + ("rows" in s) + ("pinned" in s)
    active = s["state"] in ("available", "partial")
    require(present == int(active), "provide exactly one input for readable sources only")
    if "path" in s:
        require(label(s["path"]), "invalid input file")
    if "rows" in s:
        require(isinstance(s["rows"], list), "inline rows must be a list")
    fmt = s.get("format", "jsonl")
    require(
        fmt
        in ("csv", "json", "json-map", "jsonl", "bundles", "patch", "docling-table", "docling-text"),
        "unknown format",
    )
    if fmt in ("docling-table", "docling-text"):
        from .docling import validate_mapping

        require(active, "unreadable sources may omit the input mapping")
        validate_mapping(s)
    else:
        require("mapping" not in s, "mapping is only for Docling exports")
    if not active:
        require("sha256" not in s, "unreadable source must not supply object digest")
    if fmt == "json-map":
        ptr = s.get("pointer")
        require(
            active
            and isinstance(ptr, str)
            and (ptr == "" or ptr.startswith("/"))
            and not re.search(r"~(?![01])", ptr),
            "invalid JSON object pointer",
        )
    else:
        require("pointer" not in s, "pointer is only valid for json-map")
    if "rows" in s:
        require(fmt in ("jsonl", "json", "patch"), "incorrect inline format")
    if fmt == "patch":
        require(
            active and side == "after" and "base_sha256" in s,
            "patch requires a pinned before snapshot",
        )
    else:
        require("base_sha256" not in s, "unexpected patch base")
    for k in ("sha256", "base_sha256"):
        if k in s:
            require(isinstance(s[k], str) and re.fullmatch("[0-9a-f]{64}", s[k]), "invalid digest")
    require(
        strings(s.get("index", [])) and not {"_delete", "loc"} & set(s.get("index", [])),
        "bad index columns",
    )
    key = s.get("key", ["id"])
    require(
        strings(key) and key and not {"value", "loc", "_delete"} & set(key),
        "key must be stable and nonempty",
    )
    cols = s.get("columns", {})
    require(
        isinstance(cols, dict)
        and all(label(a) and label(b) for a, b in cols.items())
        and len(set(cols.values())) == len(cols),
        "columns must map input to distinct canonical names",
    )


def selectors(c):
    yield "main", c["select"]
    if "denominator" in c:
        yield "denominator", c["denominator"]
    for i, ref in enumerate(c.get("requires", [])):
        yield f"condition-{i + 1}", ref


FORMULA = (
    "op",
    "select",
    "denominator",
    "target",
    "ties",
    "expected_size",
    "requires",
    "cmp",
    "limit",
)


def formula(c):
    return {k: c[k] for k in FORMULA if k in c}


def rule_for(c, side):
    if side == "before" and "previous" in c:
        return {"id": c["id"], **c["previous"]}
    return c


def validate_claim(c, sources):
    exact(
        c,
        ["id", "op", "select"],
        [
            "title",
            "title_ja",
            "outputs",
            "denominator",
            "target",
            "ties",
            "expected_size",
            "requires",
            "cmp",
            "limit",
            "expected",
            "previous",
        ],
    )
    op = c["op"]
    require(identifier(c["id"]) and isinstance(op, str) and op in OPS, "invalid claim id or op")
    for field in ("title", "title_ja"):
        if field in c:
            require(label(c[field]), "bad title")
    require(strings(c.get("outputs", [])), "outputs must be unique labels")
    require(isinstance(c.get("requires", []), list), "requires must be a list")
    for _, sel in selectors(c):
        exact(sel, ["source"], ["where", "ids"])
        require(
            identifier(sel["source"]) and sel["source"] in sources,
            "selector source not registered on both sides",
        )
        fields = sel.get("where", {})
        require(
            isinstance(fields, dict) and all(label(k) and label(v) for k, v in fields.items()),
            "where needs exact string values",
        )
        require(
            not {"id", "loc", "value", "doc"} & fields.keys(),
            "select by ids or declared dimension columns",
        )
        if "ids" in sel:
            require(strings(sel["ids"]) and sel["ids"], "ids must be a nonempty list")
    if op == "rank":
        require(
            label(c.get("target")) and c.get("ties") in ("competition", "dense"),
            "declare target and ties",
        )
        if "expected_size" in c:
            require(
                type(c["expected_size"]) is int and c["expected_size"] > 0,
                "rank expected_size must be a positive integer",
            )
    else:
        require(not {"target", "ties", "expected_size"} & c.keys(), "rank fields on non-rank claim")
    if op == "threshold":
        require(
            c.get("cmp") in ("<", "<=", ">", ">=", "==", "!=")
            and numeric(c.get("limit")) is not None,
            "declare threshold comparator and exact decimal limit",
        )
    else:
        require(not {"cmp", "limit"} & c.keys(), "threshold fields on other operation")
    require(
        (op == "ratio" and "denominator" in c)
        or op == "threshold"
        or (op != "ratio" and "denominator" not in c),
        "bad denominator",
    )
    if "previous" in c:
        prior = c["previous"]
        exact(prior, ["op", "select"], FORMULA)
        validate_claim(dict(prior, id=c["id"]), sources)
        require(
            prior["op"] == op
            and [(role, s["source"]) for role, s in selectors(prior)]
            == [(role, s["source"]) for role, s in selectors(c)],
            "the previous formula must bind the same operator and source roles",
        )
    if "expected" in c:
        e = c["expected"]
        if op in ("absent", "threshold"):
            require(type(e) is bool, "boolean expected")
        elif op == "rank":
            exact(e, ["rank", "ties"])
            require(
                all(type(a) is int and a >= 1 for a in e.values()),
                "expected rank and ties must be positive integers",
            )
        elif op == "text":
            require(label(e), "expected text")
        else:
            require(
                isinstance(e, str)
                and re.fullmatch(r"-?[0-9]+(?:/[1-9][0-9]*)?", e)
                and rational(Fraction(e)) == e,
                "expected must be a canonical rational string",
            )


def validate(plan):
    exact(plan, ["schema", "project", "before", "after", "claims"])
    require(plan["schema"] == SCHEMA and identifier(plan["project"]), "bad schema or project")
    for side in ("before", "after"):
        a = plan[side]
        require(isinstance(a, dict) and a and all(identifier(k) for k in a), "invalid source ids")
        for spec in a.values():
            validate_source(spec, side)
    require(
        plan["before"].keys() == plan["after"].keys(), "explicitly mark missing sources unavailable"
    )
    require(isinstance(plan["claims"], list) and plan["claims"], "at least one claim required")
    seen = set()
    for c in plan["claims"]:
        validate_claim(c, plan["before"])
        require(c["id"] not in seen, "duplicate claim id")
        seen.add(c["id"])
    dump(plan).encode()
    return plan
