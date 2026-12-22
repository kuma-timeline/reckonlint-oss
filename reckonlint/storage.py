"""Local, single-writer journal and immutable input objects.

Each batch commits both its rows and reader position. Object bytes are placed
before their manifest becomes visible. No URL or artifact label is dereferenced.
"""

from __future__ import annotations

import csv
import hashlib
import math
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from .contract import (
    Paused,
    Problem,
    digest,
    dump,
    label,
    local_file,
    parse,
    require,
    strings,
    validate,
)

STORAGE_VERSION = 4
PARSER = "flat/2"
DDL = """
CREATE TABLE IF NOT EXISTS workspace (project TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS job (
 id TEXT PRIMARY KEY, full INTEGER NOT NULL,
 state TEXT NOT NULL DEFAULT 'import', created REAL NOT NULL, parent TEXT,
 batches INTEGER NOT NULL DEFAULT 0, selected INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS edition (
 job TEXT PRIMARY KEY, specs TEXT NOT NULL, n INTEGER NOT NULL, signature TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rules (job TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS version (
 source TEXT, version TEXT, signature TEXT NOT NULL, PRIMARY KEY(source,version)
);
CREATE TABLE IF NOT EXISTS head (id INTEGER PRIMARY KEY CHECK (id=1), job TEXT, blocked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS pending(
 job TEXT, priority INTEGER, claim TEXT, revision TEXT NOT NULL, previous TEXT,
 PRIMARY KEY(job,priority,claim), UNIQUE(job,claim)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS revoked(source TEXT PRIMARY KEY, job TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dataset (
 iid INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE,
 pos INTEGER DEFAULT 0, line INTEGER DEFAULT 0, header TEXT,
 n INTEGER DEFAULT 0, docs INTEGER DEFAULT 0, done INTEGER DEFAULT 0
);
-- Retain one external digest per decoded dataset. Keep large payloads
-- out of index b-trees where they would spill into overflow pages early.
CREATE TABLE IF NOT EXISTS fact (
 ds INTEGER NOT NULL, k TEXT NOT NULL, seq INTEGER NOT NULL, body TEXT, address TEXT NOT NULL,
 PRIMARY KEY(ds,k,seq)
);
CREATE TABLE IF NOT EXISTS tag (
 ds INTEGER, field TEXT, v TEXT, k TEXT, PRIMARY KEY(ds,field,v,k)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS document (
 ds INTEGER, doc TEXT, line INTEGER, fingerprint TEXT, PRIMARY KEY(ds,doc)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS mark (
 job TEXT, source TEXT, cursor TEXT DEFAULT '', done INTEGER DEFAULT 0,
 PRIMARY KEY(job,source)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS delta (
 job TEXT, source TEXT, k TEXT, kind TEXT, PRIMARY KEY(job,source,k)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS delta_tag (
 job TEXT,source TEXT,field TEXT,v TEXT,k TEXT,PRIMARY KEY(job,source,field,v,k)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS result (
 job TEXT NOT NULL, claim TEXT NOT NULL, body TEXT NOT NULL, reused INTEGER NOT NULL,
 PRIMARY KEY(job,claim)
);
CREATE TABLE IF NOT EXISTS cache (
 signature TEXT PRIMARY KEY, evaluation TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS delivery (
 receipt TEXT PRIMARY KEY, job TEXT, body TEXT NOT NULL, acknowledged INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS seen (
 claim TEXT, revision TEXT, receipt TEXT NOT NULL, PRIMARY KEY(claim,revision)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS review (
 seq INTEGER PRIMARY KEY, job TEXT, claim TEXT, decision TEXT, note TEXT, recorded REAL NOT NULL
);
"""


def capacity(folder):
    stat = shutil.disk_usage(folder)
    return {"free": stat.free, "total": stat.total}


def available_memory():
    """Estimate free working memory. No assumption about a remote model or device quota."""
    guesses = []
    try:
        values = Path("/proc/meminfo").read_text().splitlines()
        guesses.extend(int(v.split()[1]) * 1024 for v in values if v.startswith("MemAvailable:"))
    except (OSError, ValueError, IndexError):
        pass
    try:
        limit = int(Path("/sys/fs/cgroup/memory.max").read_text())
        used = int(Path("/sys/fs/cgroup/memory.current").read_text())
        guesses.append(max(0, limit - used))
    except (OSError, ValueError):
        pass
    if not guesses:
        try:
            guesses.append(os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
        except (AttributeError, OSError, ValueError):
            pass
    return max(0, min(guesses)) if guesses else None


def default_unit():
    # Python containers, parser allocations and simultaneous old/new rows need
    # headroom. This is adjustable at resume and never limits corpus size.
    free = available_memory()
    return max(1, free // 32) if free is not None else 32 * 1024**2


class Budget:
    """Wall time and free space are safety controls, not corpus size limits."""

    def __init__(
        self, folder, *, batches=None, seconds=None, reserve=None, batch=4096, unit_bytes=None
    ):
        self.folder = folder
        self.left = batches
        self.seconds = seconds
        self.deadline = None
        self.unit = default_unit() if unit_bytes is None else unit_bytes
        require(type(self.unit) is int and 0 < self.unit < sys.maxsize, "invalid per-record budget")
        self.batch = batch
        self.reserve = (
            reserve if reserve is not None else min(capacity(folder)["total"] // 50, 512 * 1024**2)
        )
        require(
            type(batch) is int
            and batch > 0
            and type(self.reserve) is int
            and self.reserve >= 0
            and (seconds is None or (math.isfinite(seconds) and seconds > 0))
            and (batches is None or (type(batches) is int and batches >= 0)),
            "invalid budget",
        )

    def begin(self):
        self.deadline = None if self.seconds is None else time.monotonic() + self.seconds

    def guard(self, extra=0, *, timed=True):
        if capacity(self.folder)["free"] < self.reserve + extra:
            raise Paused("space reserve reached")
        if timed and (
            (self.left is not None and self.left <= 0)
            or (self.deadline is not None and time.monotonic() >= self.deadline)
        ):
            raise Paused("work budget reached")

    def commit(self, db, job):
        db.execute("UPDATE job SET batches=batches+1 WHERE id=?", (job,))
        db.commit()
        if self.left is not None:
            self.left -= 1


def private_dir(p):
    require(not p.is_symlink(), "unexpected symlink in workspace")
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(p.is_dir(), "not a directory")
    if os.name == "posix":
        require(
            p.stat().st_uid == os.getuid() and p.stat().st_mode & 0o077 == 0,
            "use a private workspace (mode 0700)",
        )


@contextmanager
def journal(path, project=None):
    home = Path(path).absolute()
    if project is None:
        require((home / "journal.db").is_file(), "workspace not initialized")
    private_dir(home)
    private_dir(home / "objects")
    file = home / "journal.db"
    for suffix in ("", "-wal", "-shm", "-journal"):
        require(not Path(str(file) + suffix).is_symlink(), "symlink at journal path")
    if not file.exists():
        file.touch(mode=0o600, exist_ok=False)
    db = sqlite3.connect(file, timeout=15)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA temp_store=FILE")
        db.execute("PRAGMA cache_size=-24576")
        require(
            db.execute("PRAGMA user_version").fetchone()[0] in (0, STORAGE_VERSION),
            "unsupported journal version",
        )
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        if project is not None:
            db.executescript(DDL)
            db.execute(f"PRAGMA user_version={STORAGE_VERSION}")
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT project FROM workspace").fetchone()
            if old is None:
                db.execute("INSERT INTO workspace VALUES(?)", (project,))
            else:
                require(old[0] == project, "different project: select another workspace")
            db.commit()
        yield db
    finally:
        db.close()


@contextmanager
def writer(folder):
    """Coordinate multiple local processes. An OS lock expires on process death."""
    private_dir(Path(folder))
    path = Path(folder) / ".writer"
    require(not path.is_symlink(), "unsafe writer lock")
    with path.open("a+b") as f:
        try:
            if os.name == "posix":
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as e:
            raise Problem("workspace has an active writer") from e
        yield


def filehash(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def object_path(home, sha):
    require(
        isinstance(sha, str) and len(sha) == 64 and all(x in "0123456789abcdef" for x in sha),
        "invalid object identifier",
    )
    p = Path(home) / "objects" / sha
    require(not p.is_symlink(), "symlink object")
    return p


def identify(s, sha, size):
    s["sha256"] = sha
    s["size"] = size
    # The conversion cache depends on the decoder, not on the date of retrieval.
    s["ds"] = digest(
        [
            PARSER,
            sha,
            s.get("format", "jsonl"),
            s.get("columns", {}),
            s.get("key", ["id"]),
            s.get("index", []),
            s["extractor"],
            s["schema_id"],
            s.get("pointer"),
            s.get("mapping"),
        ]
    )


def store_object(home, s, root, budget):
    if s.pop("pinned", False):
        p = object_path(home, s["sha256"])
        require(p.is_file() and filehash(p) == s["sha256"], "pinned object missing or damaged")
        identify(s, s["sha256"], p.stat().st_size)
        return
    if "rows" not in s and "path" not in s:
        return
    inline = s.pop("rows", None)
    source = local_file(root, s.pop("path")) if inline is None else None
    declared = s.get("sha256")
    budget.guard(timed=False)
    if source and declared:
        p = object_path(home, declared)
        if p.is_file():
            require(
                filehash(source) == declared and filehash(p) == declared,
                "input or stored object digest mismatch",
            )
            identify(s, declared, p.stat().st_size)
            return
    h = hashlib.sha256()
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=Path(home) / "objects", prefix=".stage-", delete=False
        ) as out:
            tmp = Path(out.name)

            def append(b):
                budget.guard(len(b), timed=False)
                h.update(b)
                out.write(b)

            if source:
                with source.open("rb") as f:
                    initial = os.fstat(f.fileno())
                    while chunk := f.read(1024 * 1024):
                        append(chunk)
                    end = os.fstat(f.fileno())
                    require(
                        (initial.st_mtime_ns, initial.st_size) == (end.st_mtime_ns, end.st_size),
                        "input changed during capture",
                    )
            else:
                if s.get("format") == "json":
                    append(dump(inline).encode())
                else:
                    for row in inline:
                        append((dump(row) + "\n").encode())
            out.flush()
            os.fsync(out.fileno())
            size = out.tell()
        sha = h.hexdigest()
        require(not declared or sha == declared, "input digest mismatch")
        p = object_path(home, sha)
        if p.exists():
            require(filehash(p) == sha, "stored object corrupt")
        else:
            os.replace(tmp, p)
            if os.name == "posix":
                fd = os.open(p.parent, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
        identify(s, sha, size)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def stage(db, home, plan, root, budget, full=False):
    m = validate(parse(dump(plan)))
    # One active edition per project. Fence delivery during capture and on
    # failure. A withdrawal must survive even a failure on a different file.
    previous = db.execute("SELECT job,blocked FROM head").fetchone()
    with db:
        db.execute("INSERT OR REPLACE INTO head VALUES(1,?,1)", (previous[0] if previous else None,))
        for side in ("before", "after"):
            for sid, s in m[side].items():
                if s["state"] == "withdrawn":
                    db.execute("INSERT OR IGNORE INTO revoked VALUES(?,?)", (sid, s["version"]))
    for sid, s in m["after"].items():
        if db.execute("SELECT 1 FROM revoked WHERE source=?", (sid,)).fetchone():
            require(
                s["state"] == "withdrawn",
                "withdrawn source cannot be reactivated under this identity",
            )
    for side in ("before", "after"):
        for sid, s in m[side].items():
            store_object(home, s, root, budget)
            if s.get("format") == "patch":
                base = m["before"][sid]
                require(
                    base.get("sha256") == s["base_sha256"]
                    and base["state"] == "available"
                    and not base.get("mapping")
                    and "pointer" not in base,
                    "wrong or unavailable patch base",
                )
                require(
                    all(
                        s.get(k) == base.get(k)
                        for k in ("columns", "key", "index", "schema_id", "extractor")
                    ),
                    "patch changed decoding rules",
                )
    validate_cached_csv(db, home, m, budget)
    job = digest([PARSER, m, bool(full)])
    if db.execute("SELECT 1 FROM job WHERE id=?", (job,)).fetchone():
        if previous and not previous["blocked"]:
            with db:
                db.execute("UPDATE head SET blocked=0")
        return job
    # A paused or failed observation never had a deliverable queue.
    # Link to the last completed observation. Its pending corrections must
    # survive even if several later imports were abandoned before this one.
    parent = previous["job"] if previous else None
    if parent:
        prior = db.execute("SELECT state,parent FROM job WHERE id=?", (parent,)).fetchone()
        require(prior, "missing predecessor")
        if prior["state"] != "done":
            parent = prior["parent"]
    with db:
        db.execute(
            "INSERT INTO job(id,full,created,parent) VALUES (?,?,?,?)",
            (job, int(full), time.time(), parent),
        )
        # Keep the immutable plan off the hot row. Updating a counter on a
        # multi-megabyte SQLite row can copy its overflow pages for every rule.
        # The delivery journal only needs the source specs and the queued rule.
        specs = {k: v for k, v in m.items() if k != "claims"}
        n = len(m["claims"])
        db.execute(
            "INSERT INTO edition VALUES(?,?,?,?)",
            (job, dump(specs), n, digest([job, bool(full), specs, n])),
        )
        db.execute("INSERT INTO rules VALUES(?,?)", (job, dump(m["claims"])))
        for side in ("before", "after"):
            for sid, s in m[side].items():
                sig = digest({k: v for k, v in s.items() if k not in ("captured_at", "index", "ds")})
                db.execute("INSERT OR IGNORE INTO version VALUES (?,?,?)", (sid, s["version"], sig))
                require(
                    db.execute(
                        "SELECT signature FROM version WHERE source=? AND version=?",
                        (sid, s["version"]),
                    ).fetchone()[0]
                    == sig,
                    "immutable version reused with different evidence or conditions",
                )
                if "ds" in s:
                    db.execute("INSERT OR IGNORE INTO dataset(id) VALUES(?)", (s["ds"],))
                if side == "after":
                    db.execute("INSERT INTO mark(job,source) VALUES(?,?)", (job, sid))
        db.execute("UPDATE head SET job=?,blocked=0", (job,))
    return job


def load_edition(db, job):
    row = db.execute(
        """SELECT j.*,e.n,e.specs,e.signature FROM job j
           JOIN edition e ON j.id=e.job WHERE j.id=?""",
        (job,),
    ).fetchone()
    require(row, "unknown job or missing edition")
    specs = parse(row["specs"])
    require(
        digest([job, bool(row["full"]), specs, row["n"]]) == row["signature"],
        "damaged edition",
    )
    return row, specs


def load_job(db, job):
    row, m = load_edition(db, job)
    saved = db.execute("SELECT body FROM rules WHERE job=?", (job,)).fetchone()
    require(saved, "missing rule manifest")
    m["claims"] = parse(saved[0])
    require(
        digest([PARSER, m, bool(row["full"])]) == job and len(m["claims"]) == row["n"],
        "damaged manifest",
    )
    return row, m


CSV_LOCK = threading.RLock()


def record_too_large():
    raise Paused(
        "one record exceeds the current memory budget. Increase --unit-bytes on resume, or split the input in a new plan"
    )


def limited(f, n):
    b = f.readline(n + 1)
    if len(b) > n:
        record_too_large()
    return b


def csv_quotes(line, quoted):
    """csv.reader(strict=True) still accepts quotes in the middle of a bare field."""
    require("\x00" not in line, "NUL in CSV")
    pos = 0
    while (i := line.find('"', pos)) >= 0:
        pos = i + 1
        if quoted:
            if line.startswith('"', pos):
                pos += 1
            else:
                quoted = False
        else:
            require(i == 0 or line[i - 1] == ",", "quote in unquoted CSV field")
            quoted = True
    return quoted


def validate_cached_csv(db, home, m, budget):
    """Revalidate pre-upgrade CSV bytes once before reusing a ledger or resuming it.

    Decoding of valid inputs is unchanged. Preserve the existing immutable
    version, dataset and job identities. New prefixes go through records().
    """
    specs = {
        s["ds"]: s
        for side in ("before", "after")
        for s in m[side].values()
        if s.get("format") == "csv" and "ds" in s
    }
    if not specs:
        return
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS csv_profile_1 (ds TEXT PRIMARY KEY) WITHOUT ROWID")
        for ds, s in specs.items():
            if db.execute("SELECT 1 FROM csv_profile_1 WHERE ds=?", (ds,)).fetchone():
                continue
            cached = db.execute("SELECT pos,done FROM dataset WHERE id=?", (ds,)).fetchone()
            if cached and (cached["pos"] or cached["done"]):
                with object_path(home, s["sha256"]).open("rb") as f:
                    start = {"line": 0, "header": None, "pos": 0}
                    for _ in records(f, s, start, budget.unit):
                        budget.guard(timed=False)
            db.execute("INSERT INTO csv_profile_1 VALUES(?)", (ds,))


def records(f, s, state, unit):
    """Yield (physical line, byte offset or array cursor, header, rows, document)."""
    fmt = s.get("format", "jsonl")
    line = state["line"]
    if fmt in ("docling-table", "docling-text", "json", "json-map") and s["size"] > unit:
        record_too_large()
    if fmt in ("docling-table", "docling-text"):
        from .docling import extract

        doc = parse(f.read().decode("utf-8-sig"))
        for i, (data, locator) in enumerate(extract(doc, s), 1):
            if i > state["pos"]:
                yield i, i, None, [(data, locator)], None
        return
    if fmt in ("json", "json-map"):
        data = parse(f.read().decode("utf-8-sig"))
        if fmt == "json-map":
            for name in s["pointer"].split("/")[1:]:
                field = name.replace("~1", "/").replace("~0", "~")
                require(isinstance(data, dict) and field in data, "missing object at JSON pointer")
                data = data[field]
            require(isinstance(data, dict), "expected a JSON map")
            for i, (key, value) in enumerate(data.items(), 1):
                if i <= state["pos"]:
                    continue
                address = s["pointer"] + "/" + key.replace("~", "~0").replace("/", "~1")
                yield i, i, None, [({"id": key, "value": value}, address)], None
            return
        require(isinstance(data, list), "JSON source must be a list")
        for i in range(state["pos"], len(data)):
            yield i + 1, i + 1, None, [(data[i], f"/{i}")], None
        return
    f.seek(state["pos"])
    if state["pos"] == 0 and f.read(3) != b"\xef\xbb\xbf":
        f.seek(0)
    if fmt == "csv":
        # The standard-library CSV field size setting is process-global.
        with CSV_LOCK:
            old_limit = csv.field_size_limit()
            start = f.tell()

            def lines():
                quoted = False
                while raw := limited(f, unit - (f.tell() - start)):
                    line = raw.decode("utf-8")
                    quoted = csv_quotes(line, quoted)
                    yield line

            try:
                csv.field_size_limit(sys.maxsize)
                reader = csv.reader(lines(), strict=True)
                header = parse(state["header"]) if state["header"] else next(reader, [])
                require(strings(header) and header, "CSV needs unique, nonempty headers")
                columns = s.get("columns", {})
                require(columns.keys() <= set(header), "CSV is missing a mapped input column")
                require(len({columns.get(k, k) for k in header}) == len(header), "column collision")
                start = f.tell()
                for values in reader:
                    require(len(header) == len(values), "ragged CSV record")
                    n = line + reader.line_num
                    start = f.tell()
                    yield (
                        n,
                        start,
                        dump(header),
                        [(dict(zip(header, values, strict=True)), f"csv:end-line:{n}")],
                        None,
                    )
            finally:
                csv.field_size_limit(old_limit)
        return
    while raw := limited(f, unit):
        line += 1
        x = parse(raw.decode("utf-8"))
        if fmt == "bundles":
            require(
                isinstance(x, dict)
                and set(x) == {"doc", "blocks"}
                and label(x["doc"])
                and isinstance(x["blocks"], list)
                and x["blocks"],
                "invalid document bundle",
            )

            def expand(x, line):
                for i, r in enumerate(x["blocks"]):
                    require(isinstance(r, dict) and "doc" not in r, "invalid nested block")
                    yield {**r, "doc": x["doc"]}, f"jsonl:{line}/blocks/{i}"

            yield line, f.tell(), None, expand(x, line), (x["doc"], digest(raw))
        else:
            yield line, f.tell(), None, [(x, f"jsonl:{line}")], None


def normalize(r, s, address):
    require(isinstance(r, dict) and all(label(k) for k in r), "expected a record")
    columns = s.get("columns", {})
    data = {columns.get(k, k): v for k, v in r.items()}
    require(len(data) == len(r), "column collision")
    keys = s.get("key", ["id"])
    require(all(label(data.get(k)) for k in keys), "missing or non-string stable key")
    key = data[keys[0]] if len(keys) == 1 else dump([data[x] for x in keys])
    if data.get("_delete") is True:
        require(
            s.get("format") == "patch" and set(data) == set(keys) | {"_delete"}, "invalid deletion"
        )
        return key, None, address
    require("_delete" not in data and not (set(data) & {"_loc", "_seq", "_key"}), "reserved field")
    for k, v in data.items():
        require(isinstance(v, str) or v is None or type(v) is int, "unsupported cell type")
        if type(v) is int:
            data[k] = str(v)
    loc = data.pop("loc", None)
    if loc is not None:
        require(label(loc), "invalid locator")
        address = address + " · " + loc
    return key, data, address


def ingest(db, home, s, budget, job):
    if "ds" not in s:
        return
    ds = s["ds"]
    state = db.execute("SELECT * FROM dataset WHERE id=?", (ds,)).fetchone()
    require(state, "missing dataset")
    if state["done"]:
        return
    local = state["iid"]
    budget.guard()
    path = object_path(home, s["sha256"])
    require(filehash(path) == s["sha256"], "object failed integrity check")
    count = state["n"]
    docs = state["docs"]
    with path.open("rb") as f:
        facts = []
        tags = []
        docrows = []

        def flush():
            db.executemany("INSERT INTO document VALUES(?,?,?,?)", docrows)
            db.executemany("INSERT INTO fact VALUES(?,?,?,?,?)", facts)
            db.executemany("INSERT OR IGNORE INTO tag VALUES(?,?,?,?)", tags)
            docrows.clear()
            facts.clear()
            tags.clear()

        start = state["pos"]
        for line, pos, header, rows, doc in records(f, s, state, budget.unit):
            if doc:
                docs += 1
                docrows.append((local, doc[0], line, doc[1]))
            for raw, address in rows:
                k, data, loc = normalize(raw, s, address)
                count += 1
                facts.append((local, k, count, None if data is None else dump(data), loc))
                if data is not None:
                    for field in s.get("index", []):
                        cell = data.get(field)
                        tags.append((local, field, cell if label(cell) else "", k))
            if len(facts) >= budget.batch or pos - start >= budget.unit:
                budget.guard(timed=False)
                flush()
                start = pos
                db.execute(
                    "UPDATE dataset SET pos=?,line=?,header=?,n=?,docs=? WHERE id=?",
                    (pos, line, header, count, docs, ds),
                )
                budget.commit(db, job)
                budget.guard()
        budget.guard(timed=False)
        flush()
        if s.get("format") == "patch":
            require(
                not db.execute(
                    "SELECT 1 FROM fact WHERE ds=? GROUP BY k HAVING count(*)>1 LIMIT 1", (local,)
                ).fetchone(),
                "patch keys must be unique",
            )
        db.execute("UPDATE dataset SET done=1,n=?,docs=? WHERE id=?", (count, docs, ds))
        budget.commit(db, job)
