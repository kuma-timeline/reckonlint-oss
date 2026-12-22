"""Check an allow-listed release tree. This is one layer, alongside human review."""

from __future__ import annotations

import hashlib
import json
import re
import struct
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "private-key-envelope": r"-----BEGIN (?:(?:RSA|EC|OPENSSH|DSA) )?PRIVATE KEY-----",
    "provider-key": r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{25,}|AKIA[A-Z0-9]{16})\b",
    "authorization": r"(?i)\b(?:Authorization|Proxy-Authorization)\s*:\s*(?:Basic|Bearer)\s+[a-z0-9._~+/=-]{8,}",
    "home-path": r"(?i)(?:/(?:home|Users|workspace)/|[A-Z]:\\Users\\)[^\s]{2,}",
    "cloud-object": r"\b(?:libfile_|file_)[0-9a-f]{24,}",
    "credential-uri": r"(?i)\b(?:https?|postgres(?:ql)?|mysql|ssh)://[^/\s:@]+:[^/\s@]+@(?!example\.(?:org|invalid)\b)",
    "email": r"(?i)(?<![\w/])[a-z0-9._+-]+@(?!example\.(?:org|invalid|com)\b)[a-z0-9.-]+\.[a-z]{2,}\b",
    "secret-field": r"""(?i)["'](?:api[_-]?key|access[_-]?token|password|private[_-]?key|client[_-]?secret)["']\s*:\s*["'][^"'\s]{12,}""",
}
TEXT = {".md", ".txt", ".toml", ".py", ".css", ".json", ".csv", ".jsonl", ".yml", ".in", ""}
FORBIDDEN = {
    ".env",
    ".writer",
    "journal.db",
    ".netrc",
    "credentials.json",
    "__pycache__",
    ".venv",
    "node_modules",
}


def inspect_bytes(name, data):
    if any(part in FORBIDDEN for part in Path(name).parts):
        return ["forbidden-name"]
    if name in ("docs/demo.png", "docs/ons.png"):
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            return ["invalid-png"]
        pos = 8
        end = False
        while pos + 12 <= len(data):
            length = struct.unpack(">I", data[pos : pos + 4])[0]
            kind = data[pos + 4 : pos + 8]
            if kind not in {b"IHDR", b"IDAT", b"IEND", b"sRGB", b"gAMA", b"cHRM", b"pHYs"}:
                return ["unreviewed-png-metadata"]
            pos += length + 12
            if kind == b"IEND":
                end = True
                break
        return [] if end and pos == len(data) else ["trailing-or-broken-png"]
    if Path(name).suffix not in TEXT or b"\0" in data:
        return ["unexpected-binary"]
    try:
        s = data.decode("utf-8")
    except UnicodeDecodeError:
        return ["invalid-utf8"]
    return [label for label, pattern in PATTERNS.items() if re.search(pattern, s)]


def fingerprint(root, paths):
    return "".join(
        hashlib.sha256((root / name).read_bytes()).hexdigest() + "  " + name + "\n"
        for name in sorted(paths)
    )


def audit(root):
    allow = (root / "release-files.txt").read_text(encoding="utf-8").splitlines()
    if any(
        not name or ".." in Path(name).parts or Path(name).is_absolute() or "\\" in name
        for name in allow
    ):
        raise ValueError("unsafe release path")
    if len(set(s.casefold() for s in allow)) != len(allow):
        raise ValueError("duplicate release path")
    paths = set()
    findings = Counter()
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if rel.parts[0] == ".git":
            continue
        if path.is_symlink():
            findings["symlink"] += 1
            continue
        if path.is_dir():
            continue
        name = rel.as_posix()
        if name == "SHA256SUMS":
            continue
        if not path.is_file() or name not in allow:
            findings["unlisted"] += 1
            continue
        paths.add(name)
        findings.update(inspect_bytes(name, path.read_bytes()))
    missing = set(allow) - paths
    if missing:
        findings["missing"] += len(missing)
    if (root / "SHA256SUMS").is_file() and not findings:
        if fingerprint(root, paths) != (root / "SHA256SUMS").read_text(encoding="utf8"):
            findings["digest"] += 1
    return dict(files=len(paths), findings=dict(findings))


if __name__ == "__main__":
    result = audit(ROOT)
    print(json.dumps(result, sort_keys=True))
    sys.exit(int(bool(result["findings"])))
