"""Stage a downstream example in a new directory. No Git, network or overwrite."""

from __future__ import annotations

import argparse
import hashlib
import re
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

NAME = "reckonlint-0.1.0rc4-py3-none-any.whl"
TEMPLATE = Path(__file__).resolve().parents[1] / "examples/ci/reckonlint.yml"


def stage(wheel: Path, expected: str, dest: Path, *, example=False, public=False):
    if wheel.name != NAME or not wheel.is_file() or wheel.is_symlink():
        raise ValueError(f"use the reviewed {NAME}")
    if not re.fullmatch("[0-9a-f]{64}", expected):
        raise ValueError("provide the reviewed lowercase SHA-256")
    data = wheel.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("wheel digest differs from your pin")
    text = TEMPLATE.read_text(encoding="utf-8")
    if text.count("__PIN_SHA256__") != 1 or NAME not in text:
        raise ValueError("review the workflow template")
    if text.count("--github --counts") != 1:
        raise ValueError("review the default reporting mode")
    if public:
        text = text.replace("--github --counts", "--github --public")
    sample = {}
    if example:
        names = ["reckonlint.toml", "brief.md", "2026-10.csv", "2026-11.csv", "SOURCE.md"]
        if public:
            names.append("reckonlint-ci.toml")
        with ZipFile(BytesIO(data)) as z:
            for name in names:
                path = "reckonlint/starter/" + name
                if z.namelist().count(path) != 1 or z.getinfo(path).file_size > 65536:
                    raise ValueError("unexpected starter files")
                sample[name] = z.read(path)
    dest.mkdir(mode=0o700)
    for name, body in sample.items():
        with (dest / name).open("xb") as f:
            f.write(body)
    wheel_dir = dest / "tooling/reckonlint"
    wheel_dir.mkdir(parents=True)
    with (wheel_dir / NAME).open("xb") as f:
        f.write(data)
    folder = dest / ".github/workflows"
    folder.mkdir(parents=True)
    with (folder / "reckonlint.yml").open("x", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("__PIN_SHA256__", expected))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("wheel", type=Path)
    p.add_argument("--sha256", required=True)
    p.add_argument("--out", type=Path, required=True, help="new staging folder")
    p.add_argument(
        "--example",
        action="store_true",
        help="include an intentionally stale public ONS example for local practice",
    )
    p.add_argument(
        "--public",
        action="store_true",
        help="enable only protected per-marker permissions. The sample adds them only with --example",
    )
    args = p.parse_args()
    try:
        stage(args.wheel, args.sha256, args.out, example=args.example, public=args.public)
    except (BadZipFile, ValueError, OSError) as e:
        p.exit(3, f"Staging stopped. {e}\n")
    print("Staged a pinned tool and workflow. Review before adoption. Read examples/ci/README.md.")
    if args.example:
        print("Public practice data included. Expect a review on line 3.")
    if args.public:
        print("Opt-in reporting enabled. Only approved base locations can appear.")
