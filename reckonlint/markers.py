"""Single streaming check for explicit, visible numeric spans in ordinary prose.

Reject ambiguous source contexts. No Markdown rendering or natural-language inference.
"""

from __future__ import annotations

import re
import unicodedata

from .contract import require

MARK = re.compile(r"<!--rl:([A-Za-z0-9][A-Za-z0-9_.-]*)-->([^<\r\n]*)<!--/rl-->")
TOKEN = re.compile(r"<!--\s*/?\s*rl\b", flags=re.I)
PROTECTED = re.compile(
    r"<(/?)(pre|code|script|style|template|textarea|noscript|title|xmp|iframe)\b", re.I
)
HTML = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s|/?>)")
ENTITY = r"&(?:#[xX][0-9a-fA-F]+|#[0-9]+|[a-zA-Z][a-zA-Z0-9]+);"
LEFT = re.compile(r"(?:[\\+\d%−-]|\d[.,eE])$")
RIGHT = re.compile(r"(?:[+\d%−-]|[.,]\d|[eE][+\d-]|\\[+\d%−.,-])")
END_ENTITY = re.compile(ENTITY + "$")
START_ENTITY = re.compile(ENTITY)


def contexts(section, inside, code):
    for part in re.finditer(r"<!--|-->|\x60+", section):
        if part[0].startswith(chr(96)):
            if not inside and code in (0, len(part[0])):
                code = 0 if code else len(part[0])
        elif not code:
            inside = part[0] == "<!--"
    return inside, code


def marked_lines(path, limit, *, sha=None, budget=None):
    """Yield validated (line, match) pairs. The caller must exhaust the stream."""
    fence = ""
    hidden = False
    inline = 0
    block = ""
    with path.open("rb") as stream:
        number = 0
        while raw := stream.readline(limit + 1):
            if budget:
                budget()
            number += 1
            require(len(raw) <= limit, "article line exceeds --unit-bytes")
            if sha is not None:
                sha.update(raw)
            line = raw.decode("utf-8")
            require("\r" not in line.removesuffix("\r\n"), "use LF or CRLF")
            marked = TOKEN.search(line) is not None
            match = re.match(r"^ {0,3}([\x60]{3,}|~{3,})(.*)$", line)
            if match:
                tag, rest = match.groups()
                if not fence:
                    fence = tag
                elif tag[0] == fence[0] and len(tag) >= len(fence) and not rest.strip():
                    fence = ""
                require(not marked, f"marker in fence on line {number}")
                continue
            if fence:
                require(not marked, f"marker inside a code sample on line {number}")
                continue
            if marked:
                require(
                    not block
                    and not HTML.search(line)
                    and not re.match(r"^(?: {4}|\t| {0,3}\[[^\]]+\]:)", line),
                    f"mark ordinary prose outside HTML or code on line {number}",
                )
                require(
                    not any(
                        unicodedata.category(c) in {"Cf", "Cc", "Zl", "Zp"} and c not in "\t\r\n"
                        for c in line
                    ),
                    f"invisible control on marker line {number}",
                )
            for tag in PROTECTED.finditer(line):
                closing, name = tag.groups()
                if not closing and not block:
                    block = name.lower()
                elif closing and block == name.lower():
                    block = ""
            if not line.strip():
                inline = 0
            pos = count = 0
            for mark in MARK.finditer(line):
                prefix = line[pos : mark.start()]
                hidden, inline = contexts(prefix, hidden, inline)
                require(
                    not hidden and not inline, f"marker inside a comment or code on line {number}"
                )
                left = unicodedata.normalize("NFKC", prefix[-5:])
                right = unicodedata.normalize("NFKC", line[mark.end() : mark.end() + 5])
                require(
                    (not count or bool(prefix))
                    and not prefix.endswith("-->")
                    and not line.startswith("<!--", mark.end())
                    and not LEFT.search(left)
                    and not RIGHT.match(right)
                    and not END_ENTITY.search(prefix)
                    and not START_ENTITY.match(line, mark.end()),
                    f"mark the whole number and suffix on line {number}",
                )
                pos = mark.end()
                count += 1
                yield number, mark
            require(
                sum(1 for _ in TOKEN.finditer(line)) == 2 * count,
                f"invalid article marker on line {number}",
            )
            hidden, inline = contexts(line[pos:], hidden, inline)
