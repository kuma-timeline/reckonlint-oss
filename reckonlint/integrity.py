"""Streaming comparison against a freshly reconstructed, job-local evidence set."""

from __future__ import annotations

from itertools import zip_longest

from .contract import require
from .query import dataset_key

# Keep each query in primary-key order. Local surrogate IDs and batch boundaries
# can differ between workspaces, even with identical raw inputs and traces.
BY_DATASET = (
    "SELECT n,docs,done FROM dataset WHERE iid=?",
    "SELECT k,seq,body,address FROM fact WHERE ds=? ORDER BY k,seq",
    "SELECT field,v,k FROM tag WHERE ds=? ORDER BY field,v,k",
    "SELECT doc,line,fingerprint FROM document WHERE ds=? ORDER BY doc",
)
BY_JOB = (
    "SELECT source,k,kind FROM delta WHERE job=? ORDER BY source,k",
    "SELECT source,field,v,k FROM delta_tag WHERE job=? ORDER BY source,field,v,k",
    "SELECT source,done FROM mark WHERE job=? ORDER BY source",
)


def compare_materialized(db, fresh, manifest, job, replay):
    """Check all decoded inputs for the job, including unselected rows and locations."""

    def identical(sql, key, reference):
        left = db.execute(sql, (key,))
        right = fresh.execute(sql, (reference,))
        for a, b in zip_longest(left, right):
            require(
                a is not None and b is not None and tuple(a) == tuple(b),
                "stored evidence or change index differs from a fresh import",
            )

    datasets = {s["ds"] for side in ("before", "after") for s in manifest[side].values() if "ds" in s}
    for ds in sorted(datasets):
        local, other = dataset_key(db, ds), dataset_key(fresh, ds)
        for sql in BY_DATASET:
            identical(sql, local, other)
    for sql in BY_JOB:
        identical(sql, job, replay)
