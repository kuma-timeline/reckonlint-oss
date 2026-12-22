"""Build only a reviewed, local source tree. Never upload or publish.

The two package builds start from independent copies. A third party can
recreate the artifacts with Python 3.12.16, setuptools 84.2.1, wheel 0.48.0.
"""

from __future__ import annotations

import argparse
import base64
import csv
import email
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

EPOCH = 1797897600
TIME = (2026, 12, 22, 0, 0, 0)
META = {
    "PKG-INFO",
    "setup.cfg",
    "reckonlint.egg-info/PKG-INFO",
    "reckonlint.egg-info/SOURCES.txt",
    "reckonlint.egg-info/dependency_links.txt",
    "reckonlint.egg-info/top_level.txt",
    "reckonlint.egg-info/entry_points.txt",
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def validate_name(name):
    p = PurePosixPath(name)
    assert (
        not p.is_absolute() and ".." not in p.parts and "\\" not in name and p.as_posix() == name
    ), name


def check_data(name, data):
    if name.endswith(".png"):
        assert name.endswith(("docs/demo.png", "docs/ons.png"))
        return
    content = data.decode("utf-8")
    assert not re.search(r"(?i)https?://[^\s:/]+:[^\s@]+@(?!example\.org)", content), name


def makezip(target, items):
    seen = set()
    with ZipFile(target, "x", ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in sorted(items.items()):
            validate_name(name)
            assert name.casefold() not in seen
            seen.add(name.casefold())
            h = ZipInfo(name, TIME)
            h.external_attr = 0o100644 << 16
            h.create_system = 3
            z.writestr(h, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(target) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == len(items)
        for k, v in items.items():
            assert z.read(k) == v


def normalized_sdist(raw, name, files, out):
    contents = {}
    with tarfile.open(raw, "r:gz") as t:
        for m in t.getmembers():
            validate_name(m.name)
            if m.isdir():
                continue
            assert m.isfile() and m.name.startswith(name + "/")
            rel = m.name[len(name) + 1 :]
            assert rel not in contents
            d = t.extractfile(m).read()
            check_data(rel, d)
            if rel in files:
                assert files[rel] == d, rel
            else:
                assert rel in META, rel
            contents[rel] = d
    required = {n for n in files if not n.startswith(".") and n != "release-files.txt"}
    assert required <= contents.keys(), required - contents.keys()
    with (
        out.open("xb") as f,
        gzip.GzipFile(filename="", mode="wb", compresslevel=9, mtime=EPOCH, fileobj=f) as g,
        tarfile.open(fileobj=g, mode="w", format=tarfile.PAX_FORMAT) as t,
    ):
        for rel, d in sorted(contents.items()):
            item = tarfile.TarInfo(name + "/" + rel)
            item.mode = 0o644
            item.uid = item.gid = 0
            item.mtime = EPOCH
            item.size = len(d)
            t.addfile(item, io.BytesIO(d))
    return len(contents)


def check_wheel(path, name, files):
    info = name + ".dist-info/"
    metadata = {
        "METADATA",
        "WHEEL",
        "entry_points.txt",
        "top_level.txt",
        "RECORD",
        "licenses/LICENSE",
        "licenses/THIRD_PARTY.md",
        "licenses/examples/publishing/LICENSE-TURBOVEC.txt",
        "licenses/examples/cldr/LICENSE-UNICODE.txt",
    }
    with ZipFile(path) as z:
        assert z.testzip() is None
        paths = set(z.namelist())
        assert len(z.namelist()) == len(paths)
        assert paths == {info + k for k in metadata} | {
            k for k in files if k.startswith("reckonlint/")
        }, paths
        record = list(csv.reader(io.StringIO(z.read(info + "RECORD").decode("utf-8"))))
        assert {r[0] for r in record} == paths and len(record) == len(paths)
        for f, digest, n in record:
            validate_name(f)
            d = z.read(f)
            check_data(f, d)
            assert (z.getinfo(f).external_attr >> 16) & 0o170000 != 0o120000
            if f.startswith("reckonlint/"):
                assert d == files[f]
            if f.startswith(info + "licenses/"):
                assert d == files[f.removeprefix(info + "licenses/")]
            if f == info + "RECORD":
                assert not digest and not n
            else:
                assert str(len(d)) == n
                assert digest == "sha256=" + base64.urlsafe_b64encode(
                    hashlib.sha256(d).digest()
                ).decode().rstrip("=")
        meta = email.message_from_bytes(z.read(info + "METADATA"))
        assert meta["Name"] == "reckonlint" and not meta.get_all("Requires-Dist")
        assert (
            meta["License-Expression"] == "Apache-2.0 AND OGL-UK-3.0"
            and meta["Requires-Python"] == ">=3.11"
        )
        assert "reckonlint = reckonlint.cli:entry" in z.read(info + "entry_points.txt").decode()
        return len(paths)


def build_backend(cwd, target, kind):
    env = dict(
        os.environ,
        PYTHONHASHSEED="0",
        SOURCE_DATE_EPOCH=str(EPOCH),
        PYTHONDONTWRITEBYTECODE="1",
        PIP_NO_INDEX="1",
        PIP_DISABLE_PIP_VERSION_CHECK="1",
    )
    env.pop("PYTHONPATH", None)
    code = """import sys
def offline(action, args):
    if action.startswith('socket.'): raise RuntimeError('offline build')
sys.addaudithook(offline)
from setuptools import build_meta
getattr(build_meta,'build_'+sys.argv[1])(sys.argv[2])
"""
    r = subprocess.run(
        [sys.executable, "-B", "-c", code, kind, str(target)],
        env=env,
        cwd=cwd,
        capture_output=True,
    )
    if r.returncode:
        raise ValueError((kind, r.stderr.decode(errors="replace")[-1100:]))
    return next(target.glob("*.tar.gz" if kind == "sdist" else "*.whl"))


def build(source, files, name, output, temp):
    output.mkdir()
    checksum = "".join(sha(v) + "  " + k + "\n" for k, v in sorted(files.items())).encode()
    makezip(
        output / (name + "-source.zip"),
        {name + "/" + k: v for k, v in {**files, "SHA256SUMS": checksum}.items()},
    )
    tree = temp / "tree"
    dry = temp / "tmp"
    dry.mkdir()
    for rel, data in files.items():
        f = tree / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        f.chmod(0o644)
    raw = build_backend(tree, dry, "sdist")
    assert raw.name == name + ".tar.gz"
    tar = output / raw.name
    n1 = normalized_sdist(raw, name, files, tar)
    with tarfile.open(tar) as t:
        t.extractall(temp / "replay", filter="data")
    wheel = build_backend(temp / "replay" / name, output, "wheel")
    n2 = check_wheel(wheel, name, files)
    sums = "".join(sha(p.read_bytes()) + "  " + p.name + "\n" for p in [wheel, tar]).encode()
    makezip(
        output / (name + "-install.zip"),
        {p.name: p.read_bytes() for p in [wheel, tar]} | {"SHA256SUMS": sums},
    )
    return {
        "sdist_files": n1,
        "wheel_files": n2,
        "source_files": len(files),
        "artifacts": {
            p.name: {"sha256": sha(p.read_bytes()), "bytes": p.stat().st_size}
            for p in sorted(output.iterdir())
        },
    }


def main(source, target):
    if not __debug__:
        raise SystemExit("release checks require assertions")
    root = source.resolve()
    if root != Path(__file__).resolve().parents[1]:
        raise ValueError("use this trusted checkout as the source root")
    sys.path.insert(0, str(root))
    from scripts.source_guard import audit

    result = audit(root)
    assert not result["findings"], result
    project = tomllib.loads((root / "pyproject.toml").read_text())["project"]
    assert project["name"] == "reckonlint" and project["version"] == "0.1.0rc4"
    name = project["name"] + "-" + project["version"]
    files = {
        k: (root / k).read_bytes() for k in (root / "release-files.txt").read_text().splitlines()
    }
    for k, v in files.items():
        validate_name(k)
        check_data(k, v)
    assert not target.exists() and not target.resolve().is_relative_to(root)
    with TemporaryDirectory(dir=target.parent) as d:
        refs = []
        for i in (1, 2):
            tmp = Path(d) / str(i)
            tmp.mkdir()
            refs.append(build(root, files, name, tmp / "out", tmp))
        assert refs[0] == refs[1], refs
        for file in refs[0]["artifacts"]:
            assert (Path(d) / "1" / "out" / file).read_bytes() == (
                Path(d) / "2" / "out" / file
            ).read_bytes()
        (Path(d) / "1" / "out").rename(target)
    return {"built_twice": True, "byte_match": True, "source_guard": result, **refs[0]}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("target", type=Path)
    a = p.parse_args()
    print(json.dumps(main(a.source, a.target.resolve()), sort_keys=True, indent=2))
